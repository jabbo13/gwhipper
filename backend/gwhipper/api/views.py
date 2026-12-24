"""What the page is told about drives, discs and rips."""

from typing import Self

from pydantic import BaseModel, ConfigDict

from gwhipper.drives.model import DriveState, DriveType, DriveView
from gwhipper.metadata.model import Details, Found, Release
from gwhipper.rips.choosing import ChosenBy, Doubt
from gwhipper.rips.manager import Analysis, Disc, Lookup, RipManager
from gwhipper.rips.model import Reason, Rip, RipState, Track
from gwhipper.settings import RipOptions


class Body(BaseModel):
    """Something that the page sends."""

    model_config = ConfigDict(extra="forbid")


class DiscOut(BaseModel):
    id: str
    track_count: int
    seconds: int
    lookup: Lookup
    releases: list[Release]
    is_cdr: bool
    # The folder in the library that may already hold a release, by its ID.
    already_have: dict[str, str]
    checking_library: bool
    attach_address: str
    wanted: Release | None
    barcode: str  # stored on the disc
    same_barcode: tuple[str, ...]  # the IDs of releases that have it, too
    suggested: str | None  # the ID of the release to rip, if that is clear
    doubt: Doubt | None
    others: list[Found] | None  # of the album. None means not listed yet

    @classmethod
    def of(cls, disc: Disc) -> Self:
        return cls(
            id=disc.id,
            track_count=len(disc.track_seconds),
            seconds=sum(disc.track_seconds),
            lookup=disc.lookup,
            # Their track names aren't shown, and could be a lot of text.
            releases=[r.model_copy(update={"tracks": ()}) for r in disc.releases],
            is_cdr=disc.is_cdr,
            already_have=disc.already_have,
            checking_library=disc.checking_library,
            attach_address=disc.attach_address,
            barcode=disc.barcode,
            same_barcode=disc.same_barcode,
            suggested=disc.suggested,
            doubt=disc.doubt,
            others=None
            if disc.others is None
            else [r.model_copy(update={"tracks": ()}) for r in disc.others],
            wanted=disc.wanted and disc.wanted.model_copy(update={"tracks": ()}),
        )


class RipOut(BaseModel):
    id: int
    state: RipState
    drive_name: str
    disc_id: str
    release_id: str | None
    release_group: str
    title: str
    artist: str
    tracks: tuple[Track, ...]
    options: RipOptions
    reason: Reason | None
    messages: tuple[str, ...]
    has_files: bool
    ended_at: int | None
    chosen_by: ChosenBy | None
    country: str
    # What someone typed, which can still be changed.
    details: Details | None = None
    # The drive that holds this disc now and could rip it again.
    disc_in: str | None
    # Only while ripping:
    current_track: int | None = None
    attempt: int = 1
    minutes_left: int | None = None

    @classmethod
    def of(cls, rip: Rip, manager: RipManager) -> Self:
        shown = cls(
            **rip.model_dump(include=set(cls.model_fields) & set(Rip.model_fields)),
            has_files=manager.has_files(rip),
            disc_in=manager.drive_with(rip.disc_id),
        )
        if rip.album and not rip.album.id:
            shown.details = Details.of(rip.album)
        slot = manager.slot(rip.drive_id)
        if rip.state is RipState.RIPPING and slot:
            shown.current_track = slot.progress.current
            shown.attempt = slot.progress.attempt
            shown.minutes_left = slot.minutes_left
        return shown


class HistoryRip(RipOut):
    # It still needs someone, on the Failed rips or Pending page.
    waiting: bool = False


class History(BaseModel):
    rips: list[HistoryRip]
    matching: int
    removable: int
    waiting: int


class HistoryDetails(BaseModel):
    rip: HistoryRip
    minutes: int | None  # that it took
    folder: str | None
    has_tracks: bool  # still in that folder
    no_cover: bool
    log: str | None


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
    defeats_cache: bool | None
    analysis: Analysis | None
    disc: DiscOut | None
    rip: RipOut | None

    @classmethod
    def of(cls, drive: DriveView, manager: RipManager) -> Self:
        slot = manager.slot(drive.id)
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
            defeats_cache=drive.defeats_cache,
            analysis=slot.analysis if slot else None,
            disc=DiscOut.of(slot.disc) if slot and slot.disc else None,
            rip=RipOut.of(slot.rip, manager) if slot and slot.rip else None,
        )
