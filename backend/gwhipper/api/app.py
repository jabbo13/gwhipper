"""The web server: its addresses, and what each one accepts and returns."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from gwhipper import appearance
from gwhipper.api.protection import Protection
from gwhipper.auth.service import (
    MIN_PASSWORD,
    SESSION_SECONDS,
    AuthService,
    PasswordTooShort,
    SetupNotAllowed,
    TooManyTries,
    WrongSecret,
)
from gwhipper.config import Config
from gwhipper.database import Database
from gwhipper.drives.detector import Detector, LinuxDetector
from gwhipper.drives.model import DriveSettings, DriveState, DriveType, DriveView
from gwhipper.drives.monitor import DriveMonitor
from gwhipper.drives.simulated import SimulatedDetector
from gwhipper.drives.store import DriveStore

log = logging.getLogger(__name__)
COOKIE = "gwhipper_session"
# How soon the live page stops after someone signs out elsewhere.
_SESSION_CHECK_SECONDS = 5.0

Secret = Annotated[str, Field(max_length=1024)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SetUp(Body):
    code: Secret
    password: Secret


class SignIn(Body):
    password: Secret


class ChangePassword(Body):
    current: Secret
    new: Secret


class DriveChanges(Body):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""
    location: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=100)
    ] = ""
    type: DriveType | None = None
    # AccurateRip's list runs from about -1200 to +1800 samples.
    read_offset: Annotated[int, Field(ge=-5000, le=5000, strict=True)] | None = None


class Status(BaseModel):
    setup_needed: bool
    signed_in: bool
    login_disabled: bool
    simulated: bool
    appearance: appearance.Appearance
    min_password: int = MIN_PASSWORD


class DriveOut(BaseModel):
    id: str
    device: str | None
    vendor: str
    model: str
    revision: str
    serial: str | None
    port: str
    state: DriveState
    saved: bool
    needs_setup: bool
    name: str
    location: str
    type: DriveType | None
    read_offset: int | None

    @classmethod
    def of(cls, drive: DriveView) -> "DriveOut":
        return cls(
            id=drive.id,
            device=drive.device,
            vendor=drive.vendor,
            model=drive.model,
            revision=drive.revision,
            serial=drive.serial,
            port=drive.port,
            state=drive.state,
            saved=drive.saved,
            needs_setup=drive.needs_setup,
            name=drive.settings.name,
            location=drive.settings.location,
            type=drive.settings.type,
            read_offset=drive.settings.read_offset,
        )


def create_app(config: Config, database: Database) -> FastAPI:
    auth = AuthService(database)
    store = DriveStore(database)
    simulated = (
        SimulatedDetector(config.simulated_drives) if config.simulated_drives else None
    )
    detector: Detector = simulated or LinuxDetector(config.sys_dir, config.device_dir)
    monitor = DriveMonitor(detector, store, config.check_interval)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if config.disable_login:
            log.warning("Sign-in is turned off. Anyone on your network can use this.")
        elif auth.setup_code:
            log.warning("First-time setup code: %s", auth.setup_code)
        watching = asyncio.create_task(monitor.run())
        yield
        watching.cancel()
        with suppress(asyncio.CancelledError):
            await watching

    app = FastAPI(
        title="gwhipper",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.auth = auth
    app.state.database = database
    app.state.monitor = monitor
    app.add_middleware(
        Protection,
        login_disabled=config.disable_login,
        allowed_hosts=config.allowed_hosts,
    )

    def allowed(request: Request) -> bool:
        return config.disable_login or auth.is_signed_in(request.cookies.get(COOKIE))

    def signed_in(request: Request) -> None:
        if not allowed(request):
            raise HTTPException(401, "sign_in_needed")

    def client(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def remember(request: Request, response: Response, token: str) -> None:
        forwarded = request.headers.get("x-forwarded-proto", "")
        response.set_cookie(
            COOKIE,
            token,
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="strict",
            secure="https" in (request.url.scheme, forwarded),
        )

    @app.exception_handler(TooManyTries)
    def too_many(_: Request, error: Exception) -> Response:
        seconds = error.seconds if isinstance(error, TooManyTries) else 60
        return Response(
            f'{{"detail": "too_many_tries", "seconds": {seconds}}}',
            429,
            {"Retry-After": str(seconds)},
            "application/json",
        )

    @app.exception_handler(WrongSecret)
    def wrong(_: Request, __: Exception) -> Response:
        return Response('{"detail": "wrong"}', 403, media_type="application/json")

    @app.exception_handler(PasswordTooShort)
    def too_short(_: Request, __: Exception) -> Response:
        return Response(
            '{"detail": "password_too_short"}', 422, media_type="application/json"
        )

    # --- Open to anyone

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/status")
    def status(request: Request) -> Status:
        return Status(
            setup_needed=auth.setup_needed and not config.disable_login,
            signed_in=allowed(request),
            login_disabled=config.disable_login,
            simulated=simulated is not None,
            appearance=appearance.load(database),
        )

    @app.post("/api/setup", status_code=204)
    def set_up(body: SetUp, request: Request, response: Response) -> None:
        if config.disable_login:
            raise HTTPException(409, "already_set_up")
        try:
            token = auth.set_up(body.code, body.password, client(request))
        except SetupNotAllowed:
            raise HTTPException(409, "already_set_up") from None
        remember(request, response, token)

    @app.post("/api/sign-in", status_code=204)
    def sign_in(body: SignIn, request: Request, response: Response) -> None:
        remember(request, response, auth.sign_in(body.password, client(request)))

    # --- Only for someone who is signed in

    private = APIRouter(prefix="/api", dependencies=[Depends(signed_in)])

    @private.post("/sign-out", status_code=204)
    def sign_out(request: Request, response: Response) -> None:
        auth.sign_out(request.cookies.get(COOKIE, ""))
        response.delete_cookie(COOKIE, httponly=True, samesite="strict")

    @private.post("/password", status_code=204)
    def password(body: ChangePassword, request: Request, response: Response) -> None:
        token = auth.change_password(body.current, body.new, client(request))
        remember(request, response, token)

    @private.put("/appearance", status_code=204)
    def save_appearance(body: appearance.Appearance) -> None:
        appearance.save(database, body)

    @private.get("/drives")
    def drives() -> list[DriveOut]:
        return [DriveOut.of(d) for d in monitor.drives]

    @private.put("/drives/{drive_id}")
    async def save_drive(drive_id: str, body: DriveChanges) -> DriveOut:
        drive = monitor.get(drive_id)
        if drive is None:
            raise HTTPException(404, "drive_not_found")
        settings = DriveSettings(body.name, body.location, body.type, body.read_offset)
        await asyncio.to_thread(store.save, drive, settings)
        await monitor.refresh()
        saved = monitor.get(drive_id)
        if saved is None:
            raise HTTPException(404, "drive_not_found")
        return DriveOut.of(saved)

    @private.delete("/drives/{drive_id}", status_code=204)
    async def remove_drive(drive_id: str) -> None:
        if not await asyncio.to_thread(store.remove, drive_id):
            raise HTTPException(404, "drive_not_found")
        await monitor.refresh()

    @private.get("/events", response_class=EventSourceResponse)
    async def events(request: Request) -> AsyncIterator[ServerSentEvent]:
        seen = -1
        while await asyncio.to_thread(allowed, request):
            if monitor.version != seen:
                seen = monitor.version
                current = [DriveOut.of(d).model_dump() for d in monitor.drives]
                yield ServerSentEvent(event="drives", data=current)
            await monitor.wait_for_change(seen, _SESSION_CHECK_SECONDS)
        yield ServerSentEvent(event="signed-out", data=None)

    if simulated is not None:

        @private.post("/simulation/{serial}/{action}", status_code=204)
        async def simulate(
            serial: str,
            action: Literal["insert", "insert-data", "open", "close", "unplug", "plug"],
        ) -> None:
            states = {
                "insert": DriveState.DISC_READY,
                "insert-data": DriveState.NOT_AUDIO,
                "open": DriveState.TRAY_OPEN,
                "close": DriveState.NO_DISC,
            }
            try:
                if action == "unplug":
                    simulated.unplug(serial)
                elif action == "plug":
                    simulated.plug_in(serial)
                else:
                    simulated.set_state(serial, states[action])
            except KeyError:
                raise HTTPException(404, "drive_not_found") from None
            await monitor.refresh()

    app.include_router(private)
    if config.web_dir:
        app.mount("/", StaticFiles(directory=config.web_dir, html=True))
    return app
