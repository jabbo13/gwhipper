"""The addresses for ripping."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response
from fastapi.responses import FileResponse
from pydantic import Field

from gwhipper.api.views import Body
from gwhipper.rips.manager import RipManager
from gwhipper.settings import RipOptions

_A_WEEK = "private, max-age=604800"


class StartRip(Body):
    release_id: Annotated[str, Field(max_length=64)] | None = None
    unknown: bool = False
    allow_cdr: bool = False
    already_have: bool = False  # they know that they may have it
    options: RipOptions | None = None  # None means the usual ones


class RetryRip(Body):
    options: RipOptions | None = None


def add_addresses(
    private: APIRouter,
    manager: RipManager,
    find_cover: Callable[[str], Awaitable[bytes | None]],
) -> None:
    @private.post("/drives/{drive_id}/rip", status_code=204)
    async def start(drive_id: str, body: StartRip) -> None:
        await manager.start(
            drive_id,
            body.release_id,
            body.unknown,
            body.options,
            body.allow_cdr,
            body.already_have,
        )

    @private.post("/drives/{drive_id}/look-up", status_code=204)
    async def look_up(drive_id: str) -> None:
        manager.look_up_again(drive_id)

    @private.post("/rips/{rip_id}/cancel", status_code=204)
    async def cancel(rip_id: int) -> None:
        await manager.cancel(rip_id)

    @private.post("/rips/{rip_id}/clear", status_code=204)
    async def clear(rip_id: int) -> None:
        await manager.clear(rip_id)

    @private.post("/rips/{rip_id}/retry", status_code=204)
    async def retry(rip_id: int, body: RetryRip) -> None:
        await manager.retry(rip_id, body.options)

    @private.post("/rips/{rip_id}/keep", status_code=204)
    async def keep(rip_id: int) -> None:
        await manager.keep(rip_id)

    @private.delete("/rips/{rip_id}", status_code=204)
    async def delete(rip_id: int) -> None:
        await manager.delete(rip_id)

    @private.get("/rips/{rip_id}/tracks/{number}")
    async def track(rip_id: int, number: Annotated[int, Path(ge=0, le=99)]) -> Response:
        file = await manager.track_file(rip_id, number)
        if file is None:
            raise HTTPException(404, "no_track")
        return FileResponse(file, media_type="audio/flac")

    @private.get("/covers/{release_id}")
    async def cover(release_id: str) -> Response:
        image = await find_cover(release_id)
        if image is None:
            raise HTTPException(404, "no_cover")
        kind = "image/svg+xml" if image.startswith(b"<svg") else "image/jpeg"
        return Response(image, media_type=kind, headers={"Cache-Control": _A_WEEK})
