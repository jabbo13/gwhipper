"""How gwhipper looks. Shared by every browser that uses it."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, ValidationError

from gwhipper.database import Database


class Theme(StrEnum):
    DARK = "dark"
    LIGHT = "light"
    DEVICE = "device"  # whatever the phone or computer is set to


class Highlight(StrEnum):
    """The color that marks drives that need someone."""

    YELLOW = "yellow"
    ORANGE = "orange"
    LIME = "lime"
    MINT = "mint"
    PINK = "pink"


class Appearance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme: Theme
    highlight: Highlight


DEFAULT = Appearance(theme=Theme.DARK, highlight=Highlight.YELLOW)


def load(database: Database) -> Appearance:
    rows = database.rows("SELECT value FROM settings WHERE key = 'appearance'")
    try:
        return Appearance.model_validate_json(rows[0]["value"]) if rows else DEFAULT
    except ValidationError:
        return DEFAULT


def save(database: Database, appearance: Appearance) -> None:
    with database.change() as db:
        db.execute(
            "INSERT OR REPLACE INTO settings VALUES ('appearance', ?)",
            (appearance.model_dump_json(),),
        )
