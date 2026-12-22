"""What gwhipper knows about a rip."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from gwhipper.library.names import Names
from gwhipper.settings import RipOptions


class RipState(StrEnum):
    RIPPING = "ripping"
    FINISHED = "finished"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    KEPT = "kept"  # failed, but someone chose to keep the files
    DELETED = "deleted"
    CANCELED = "canceled"


# These wait for someone to decide.
UNDECIDED = frozenset({RipState.FAILED, RipState.INTERRUPTED})


class TrackState(StrEnum):
    WAITING = "waiting"
    RIPPING = "ripping"
    RIPPED = "ripped"
    FAILED = "failed"
    # AccurateRip's answer, known only once the whole rip is done.
    ACCURATE = "accurate"
    NO_MATCH = "no_match"
    NOT_IN_DATABASE = "not_in_database"


class Reason(StrEnum):
    TRACKS_UNREADABLE = "tracks_unreadable"
    READS_DIFFER = "reads_differ"
    NO_DETAILS = "no_details"
    CANT_MOVE = "cant_move"
    WHIPPER = "whipper"
    UNPLUGGED = "unplugged"
    RESTARTED = "restarted"


class Track(BaseModel):
    model_config = ConfigDict(frozen=True)

    number: int
    title: str
    artist: str
    seconds: int
    state: TrackState = TrackState.WAITING
    file: str | None = None  # known once whipper starts on it


class Rip(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int = 0
    state: RipState = RipState.RIPPING
    drive_id: str
    drive_name: str
    disc_id: str
    release_id: str | None  # None means ripped as an unknown disc
    title: str
    artist: str
    tracks: tuple[Track, ...]
    options: RipOptions
    cdr: bool = False
    reason: Reason | None = None
    folder: str | None = None  # inside the library, or the failed or unknown folder
    names: Names | None = None  # what it should be called. None for the oldest rips
    messages: tuple[str, ...] = ()  # the last things whipper said
    on_card: bool = True  # shown on its drive's card
    started_at: int = 0
    ended_at: int | None = None
