"""The web server: its addresses, and what each one accepts and returns."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from gwhipper import appearance, simulation
from gwhipper.api import history, rips
from gwhipper.api import settings as settings_api
from gwhipper.api.protection import Protection, who
from gwhipper.api.views import Body, DriveOut, RipOut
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
from gwhipper.drives.model import DriveSettings, DriveState, DriveType
from gwhipper.drives.monitor import DriveMonitor
from gwhipper.drives.simulated import SimulatedDetector
from gwhipper.drives.store import DriveStore
from gwhipper.metadata.covers import Covers
from gwhipper.metadata.musicbrainz import USER_AGENT, MusicBrainz
from gwhipper.notify import Alerts
from gwhipper.rips.folders import Folders
from gwhipper.rips.manager import MusicBrainzLike, Refused, RipManager, Whipper

log = logging.getLogger(__name__)
COOKIE = "gwhipper_session"
_DEVICE = "gwhipper_device"  # see AuthService.new_device
_DEVICE_SECONDS = 400 * 24 * 60 * 60  # the longest that browsers allow
# How soon the live page stops after someone signs out elsewhere.
_SESSION_CHECK_SECONDS = 5.0

Secret = Annotated[str, Field(max_length=1024)]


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


class DriveOrder(Body):
    drives: Annotated[list[Annotated[str, Field(max_length=64)]], Field(max_length=100)]


class Status(BaseModel):
    setup_needed: bool
    signed_in: bool
    login_disabled: bool
    simulated: bool
    appearance: appearance.Appearance
    min_password: int = MIN_PASSWORD


def create_app(config: Config, database: Database) -> FastAPI:
    auth = AuthService(database)
    store = DriveStore(database)
    simulated = (
        SimulatedDetector(config.simulated_drives) if config.simulated_drives else None
    )
    detector: Detector = simulated or LinuxDetector(config.sys_dir, config.device_dir)
    monitor = DriveMonitor(detector, store, config.check_interval)
    web = httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=15)
    musicbrainz: MusicBrainzLike = MusicBrainz(web)
    whipper = Whipper((config.whipper,))
    if simulated:
        musicbrainz = simulated_musicbrainz = simulation.SimulatedMusicBrainz()
        whipper = Whipper(
            tuple(simulation.pretend_command()),
            lambda device: simulated_musicbrainz.current(
                simulated.disc(device)
            ).for_whipper(config.simulated_track_seconds),
        )
    # Pretend rips must never end up between someone's real albums.
    folders = Folders(config.output_dir, None if simulated else config.library_dir)
    alerts = Alerts(database)
    covers = Covers(web, config.data_dir / "covers")

    async def cover_for_files(release_id: str, group: str) -> bytes | None:
        if simulated:
            return simulation.COVER_FOR_FILES
        return await covers.for_files(release_id, group)

    manager = RipManager(
        database,
        monitor,
        detector,
        folders,
        musicbrainz,
        whipper,
        alerts,
        cover_for_files,
    )

    async def cover(release_id: str) -> bytes | None:
        if simulated:
            return simulation.draw_cover(release_id)
        return await covers.get(release_id)

    async def borrowed_cover(release_id: str, group: str) -> bytes | None:
        if simulated:
            has_one = simulation.draw_cover(release_id) is not None
            return None if has_one else simulation.draw_cover(group)
        return await covers.borrowed(release_id, group)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if config.disable_login:
            log.warning("Sign-in is turned off. Anyone on your network can use this.")
        elif auth.setup_code:
            log.warning("First-time setup code: %s", auth.setup_code)
        await manager.recover()
        watching = asyncio.create_task(monitor.run())
        yield
        watching.cancel()
        with suppress(asyncio.CancelledError):
            await watching
        await manager.close()
        await alerts.finish()
        await web.aclose()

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
    app.state.manager = manager
    app.state.folders = folders
    app.add_middleware(
        Protection,
        allowed_hosts=config.allowed_hosts,
    )

    def allowed(request: Request) -> bool:
        return config.disable_login or auth.is_signed_in(request.cookies.get(COOKIE))

    def signed_in(request: Request) -> None:
        if not allowed(request):
            raise HTTPException(401, "sign_in_needed")

    def client(request: Request) -> str:
        return who(request.client.host) if request.client else "unknown"

    def remember(request: Request, response: Response, token: str) -> None:
        forwarded = request.headers.get("x-forwarded-proto", "")
        for name, value, seconds in (
            (COOKIE, token, SESSION_SECONDS),
            (_DEVICE, auth.new_device(), _DEVICE_SECONDS),
        ):
            response.set_cookie(
                name,
                value,
                max_age=seconds,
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

    @app.exception_handler(Refused)
    def refused(_: Request, error: Exception) -> Response:
        reason = error.reason if isinstance(error, Refused) else "invalid"
        folder = error.folder if isinstance(error, Refused) else None
        return JSONResponse({"detail": reason, "folder": folder}, 409)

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
        device = request.cookies.get(_DEVICE)
        token = auth.sign_in(body.password, client(request), device)
        remember(request, response, token)

    # --- Only for someone who is signed in

    private = APIRouter(prefix="/api", dependencies=[Depends(signed_in)])

    @private.post("/sign-out", status_code=204)
    def sign_out(request: Request, response: Response) -> None:
        auth.sign_out(request.cookies.get(COOKIE, ""))
        response.delete_cookie(COOKIE, httponly=True, samesite="strict")

    @private.post("/password", status_code=204)
    def password(body: ChangePassword, request: Request, response: Response) -> None:
        device = request.cookies.get(_DEVICE)
        token = auth.change_password(body.current, body.new, client(request), device)
        remember(request, response, token)

    @private.put("/appearance", status_code=204)
    def save_appearance(body: appearance.Appearance) -> None:
        appearance.save(database, body)

    @private.get("/drives")
    def drives() -> list[DriveOut]:
        return [DriveOut.of(d, manager) for d in monitor.drives]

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
        return DriveOut.of(saved, manager)

    @private.delete("/drives/{drive_id}", status_code=204)
    async def remove_drive(drive_id: str) -> None:
        slot = manager.slot(drive_id)
        if slot and slot.busy:
            raise Refused("already_ripping")
        if not await asyncio.to_thread(store.remove, drive_id):
            raise HTTPException(404, "drive_not_found")
        await monitor.refresh()

    @private.put("/drive-order", status_code=204)
    async def order_drives(body: DriveOrder) -> None:
        await asyncio.to_thread(store.set_order, body.drives)
        await monitor.refresh()

    rips.add_addresses(private, manager, cover, borrowed_cover)
    history.add_addresses(private, manager)
    settings_api.add_addresses(private, database, folders, alerts)

    @private.get("/events", response_class=EventSourceResponse)
    async def events(request: Request) -> AsyncIterator[ServerSentEvent]:
        seen = -1
        while await asyncio.to_thread(allowed, request):
            if monitor.version != seen:
                seen = monitor.version
                current = {
                    "drives": [
                        DriveOut.of(d, manager).model_dump(mode="json")
                        for d in monitor.drives
                    ],
                    "failed_rips": [
                        RipOut.of(rip, manager).model_dump(mode="json")
                        for rip in manager.undecided
                    ],
                    "pending_rips": [
                        RipOut.of(rip, manager).model_dump(mode="json")
                        for rip in manager.pending
                    ],
                }
                yield ServerSentEvent(event="update", data=current)
            await monitor.wait_for_change(seen, _SESSION_CHECK_SECONDS)
        yield ServerSentEvent(event="signed-out", data=None)

    if simulated is not None:

        @private.post("/simulation/{serial}/{action}", status_code=204)
        async def simulate(
            serial: str,
            action: Literal[
                "insert-again",
                "insert-data",
                "add-to-musicbrainz",
                "open",
                "close",
                "unplug",
                "plug",
            ]
            | simulation.DiscKind,
        ) -> None:
            states = {
                "insert-data": DriveState.NOT_AUDIO,
                "open": DriveState.TRAY_OPEN,
                "close": DriveState.NO_DISC,
            }
            try:
                if action == "unplug":
                    simulated.unplug(serial)
                elif action == "plug":
                    simulated.plug_in(serial)
                elif action == "add-to-musicbrainz":
                    simulated_musicbrainz.link(simulated.disc_in(serial))
                elif action == "insert-again" or isinstance(
                    action, simulation.DiscKind
                ):
                    # The tray opens to swap a disc, as on a real drive.
                    simulated.set_state(serial, DriveState.TRAY_OPEN)
                    await monitor.refresh()
                    simulated.insert(
                        serial, None if action == "insert-again" else action
                    )
                else:
                    simulated.set_state(serial, states[action])
            except KeyError:
                raise HTTPException(404, "drive_not_found") from None
            await monitor.refresh()

    app.include_router(private)
    if config.web_dir:
        app.mount("/", StaticFiles(directory=config.web_dir, html=True))
    return app
