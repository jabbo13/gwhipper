"""Settings that people change on the page."""

from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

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
    # A rip starts when a CD is put in, if it's clear which release it is.
    automatic: bool = False
    # Only for automatic rips. Empty means no preference.
    country: Annotated[str, Field(pattern=r"^([A-Z]{2})?$")] = ""
    # Rip the only release that matches, even if it isn't from that country.
    other_country: bool = False
    # Choose between the releases that a disc could be, instead of asking. That can
    # go wrong: releases share disc IDs, and some CDs carry another one's barcode.
    pick_release: bool = False
    # Adds "(incomplete)" to the folder of a kept rip that misses tracks.
    mark_incomplete: bool = False


class Arrangement(StrEnum):
    """Which folders an album goes in."""

    ARTIST_ALBUM_YEAR = "artist_album_year"
    ARTIST_ALBUM = "artist_album"
    WHIPPER = "whipper"
    CUSTOM = "custom"


class NamingSettings(_Saved):
    arrangement: Arrangement = Arrangement.ARTIST_ALBUM_YEAR
    # Only used by the custom arrangement, but kept when another one is chosen.
    folder: Annotated[str, Field(max_length=200)] = "%A/%D (%y)"
    files: Annotated[str, Field(max_length=200)] = "%t. %n"
    windows_names: bool = True


class AlertSwitches(_Saved):
    started: bool = True
    finished: bool = True
    failed: bool = True
    interrupted: bool = True
    several_match: bool = True
    none_match: bool = True
    cdr: bool = True
    already_have: bool = True
    disc_problem: bool = True
    not_audio: bool = True

    @model_validator(mode="before")
    @classmethod
    def _keep_the_old_choice(cls, saved: Any) -> Any:
        """Up to version 0.1.2, disc_problem was also the switch for not_audio."""
        if isinstance(saved, dict) and "disc_problem" in saved:
            return {"not_audio": saved["disc_problem"], **saved}
        return saved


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
    NamingSettings: "naming",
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
