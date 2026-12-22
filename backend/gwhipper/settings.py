"""Settings that people change on the page."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from gwhipper.database import Database


class Eject(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    ALWAYS = "always"
    NEVER = "never"


class CoverArt(StrEnum):
    COMPLETE = "complete"
    FILE = "file"
    EMBED = "embed"
    OFF = "off"


class _Saved(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RipOptions(_Saved):
    """What can be changed for a single rip."""

    max_retries: Annotated[int, Field(ge=0, le=100, strict=True)] = 5
    keep_going: bool = False
    eject: Eject = Eject.SUCCESS
    cover_art: CoverArt = CoverArt.COMPLETE


class RipSettings(_Saved):
    """The usual choices, for every rip."""

    options: RipOptions = RipOptions()
    cdr_without_asking: bool = False
    # Adds "(incomplete)" to the folder of a kept rip that misses tracks.
    mark_incomplete: bool = False


class AlertSwitches(_Saved):
    started: bool = True
    finished: bool = True
    failed: bool = True
    interrupted: bool = True
    several_match: bool = True
    none_match: bool = True
    cdr: bool = True
    disc_problem: bool = True


class Introduction(StrEnum):
    RELEASES = "releases"
    ACCURATERIP = "accuraterip"


class Introductions(_Saved):
    hidden: frozenset[Introduction] = frozenset()


class Dashboard(_Saved):
    # At most this many drives side by side. None lets the page decide.
    columns: Annotated[int, Field(ge=1, le=6, strict=True)] | None = None


_KEYS: dict[type[_Saved], str] = {
    RipSettings: "ripping",
    AlertSwitches: "alerts",
    Introductions: "introductions",
    Dashboard: "dashboard",
}


def load[T: _Saved](database: Database, kind: type[T]) -> T:
    rows = database.rows("SELECT value FROM settings WHERE key = ?", _KEYS[kind])
    try:
        return kind.model_validate_json(rows[0]["value"]) if rows else kind()
    except ValidationError:
        return kind()


def save(database: Database, value: _Saved) -> None:
    with database.change() as db:
        db.execute(
            "INSERT OR REPLACE INTO settings VALUES (?, ?)",
            (_KEYS[type(value)], value.model_dump_json()),
        )
