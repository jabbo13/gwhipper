"""The addresses for ripping."""

from collections.abc import Awaitable, Callable
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException, Path, Response
from fastapi.responses import FileResponse
from pydantic import AfterValidator, BaseModel, Field, model_validator

from gwhipper.api.views import Body
from gwhipper.metadata.model import Details, Found, TrackNames
from gwhipper.metadata.musicbrainz import MOST_FOUND
from gwhipper.rips.manager import Lookup, RipManager
from gwhipper.settings import RipOptions

_A_WEEK = "private, max-age=604800"


# One line without spaces around it, whatever was pasted.
Words = Annotated[
    str,
    Field(max_length=300),
    AfterValidator(lambda text: " ".join(text.replace("\0", " ").split())),
]
DiscNumber = Annotated[int, Field(ge=1, le=99, strict=True)]


class TypedTrack(Body):
    title: Words = ""
    artist: Words = ""


class TypedDetails(Body):
    album: Words
    artist: Words = ""
    year: Annotated[str, Field(pattern=r"^(\d{4})?$")] = ""
    disc_number: DiscNumber = 1
    disc_total: DiscNumber = 1
    various: bool = False
    tracks: Annotated[tuple[TypedTrack, ...], Field(max_length=99)] = ()

    @model_validator(mode="after")
    def enough(self) -> Self:
        if not self.album or not (self.artist or self.various):
            raise ValueError("An album needs a name and an artist")
        if self.disc_number > self.disc_total:
            raise ValueError("There aren't that many discs")
        return self

    def details(self) -> Details:
        tracks = tuple(TrackNames(title=t.title, artist=t.artist) for t in self.tracks)
        return Details(**self.model_dump(exclude={"tracks"}), tracks=tracks)


class Search(Body):
    barcode: Words = ""
    artist: Words = ""
    album: Words = ""


class SearchResult(BaseModel):
    releases: list[Found]
    more: bool  # there are others, which aren't listed


class LookupResult(BaseModel):
    lookup: Lookup


class SettingUp(Body):
    waiting: bool  # for a CD to analyze the drive with


class StartedAnalysis(BaseModel):
    number: int


class Output(BaseModel):
    lines: list[str]
    now: str  # the line that whipper keeps rewriting


class StartRip(Body):
    release_id: Annotated[str, Field(max_length=64)] | None = None
    disc_number: DiscNumber | None = None  # for a release found by searching
    details: TypedDetails | None = None
    allow_cdr: bool = False
    already_have: bool = False  # they know that they may have it
    options: RipOptions | None = None  # None means the usual ones


class RetryRip(Body):
    options: RipOptions | None = None


def add_addresses(
    private: APIRouter,
    manager: RipManager,
    find_cover: Callable[[str], Awaitable[bytes | None]],
    borrow_cover: Callable[[str, str], Awaitable[bytes | None]],
) -> None:
    @private.post("/drives/{drive_id}/rip", status_code=204)
    async def start(drive_id: str, body: StartRip) -> None:
        await manager.start(
            drive_id,
            body.release_id,
            body.disc_number,
            body.details.details() if body.details else None,
            body.options,
            body.allow_cdr,
            body.already_have,
        )

    @private.put("/drives/{drive_id}/setting-up", status_code=204)
    async def setting_up(drive_id: str, body: SettingUp) -> None:
        manager.set_up(drive_id, body.waiting)

    @private.post("/drives/{drive_id}/analysis")
    async def analyze(drive_id: str) -> StartedAnalysis:
        return StartedAnalysis(number=await manager.analyze(drive_id))

    @private.delete("/drives/{drive_id}/analysis", status_code=204)
    async def cancel_analysis(drive_id: str) -> None:
        await manager.cancel_analysis(drive_id)

    @private.post("/drives/{drive_id}/eject", status_code=204)
    async def eject(drive_id: str) -> None:
        await manager.eject(drive_id)

    @private.post("/drives/{drive_id}/look-up")
    async def look_up(drive_id: str) -> LookupResult:
        return LookupResult(lookup=await manager.look_up_again(drive_id))

    @private.post("/drives/{drive_id}/other-releases", status_code=204)
    async def other_releases(drive_id: str) -> None:
        await manager.list_others(drive_id)

    @private.post("/drives/{drive_id}/search")
    async def search(drive_id: str, body: Search) -> SearchResult:
        found = await manager.search(drive_id, body.barcode, body.artist, body.album)
        return SearchResult(releases=found[:MOST_FOUND], more=len(found) > MOST_FOUND)

    @private.put("/rips/{rip_id}/details", status_code=204)
    async def details(rip_id: int, body: TypedDetails) -> None:
        await manager.set_details(rip_id, body.details())

    @private.post("/rips/{rip_id}/to-library", status_code=204)
    async def to_library(rip_id: int) -> None:
        await manager.move_to_library(rip_id)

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

    @private.get("/rips/{rip_id}/output")
    async def output(rip_id: int) -> Output:
        printed = manager.output(rip_id)
        if printed is None:
            raise HTTPException(404, "no_rip")
        lines, now = printed
        return Output(lines=lines, now=now)

    @private.get("/rips/{rip_id}/tracks/{number}")
    async def track(rip_id: int, number: Annotated[int, Path(ge=0, le=99)]) -> Response:
        file = await manager.track_file(rip_id, number)
        if file is None:
            raise HTTPException(404, "no_track")
        return FileResponse(file, media_type="audio/flac")

    @private.get("/covers/{release_id}")
    async def cover(release_id: str) -> Response:
        return _image(await find_cover(release_id))

    @private.get("/covers/{release_id}/group/{group}")
    async def borrowed_cover(release_id: str, group: str) -> Response:
        """The one of its release group, only if the release has none."""
        return _image(await borrow_cover(release_id, group))

    def _image(image: bytes | None) -> Response:
        if image is None:
            raise HTTPException(404, "no_cover")
        kind = "image/svg+xml" if image.startswith(b"<svg") else "image/jpeg"
        return Response(image, media_type=kind, headers={"Cache-Control": _A_WEEK})
