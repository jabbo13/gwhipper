"""Saved rips."""

import json
from collections.abc import Iterable
from sqlite3 import Row

from gwhipper.database import Database
from gwhipper.rips.history import Entry
from gwhipper.rips.model import Rip, RipState

_JSON = ("tracks", "options", "messages", "names", "album")


def _rip(row: Row) -> Rip:
    values = dict(row)
    for name in _JSON:
        values[name] = json.loads(values[name] or "null")
    return Rip.model_validate(values)


class RipStore:
    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, rip: Rip) -> Rip:
        values = self._values(rip)
        names = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        with self._database.change() as db:
            query = f"INSERT INTO rips ({names}) VALUES ({marks}) RETURNING *"  # noqa: S608 - fixed names
            return _rip(db.execute(query, tuple(values.values())).fetchone())

    def save(self, rip: Rip) -> None:
        values = self._values(rip)
        changes = ", ".join(f"{name} = ?" for name in values)
        ended = ", ended_at = coalesce(ended_at, unixepoch())"
        if rip.state is RipState.RIPPING:
            ended = ""
        with self._database.change() as db:
            query = f"UPDATE rips SET {changes}{ended} WHERE id = ?"  # noqa: S608 - fixed names
            db.execute(query, (*values.values(), rip.id))

    def get(self, rip_id: int) -> Rip | None:
        rows = self._database.rows("SELECT * FROM rips WHERE id = ?", rip_id)
        return _rip(rows[0]) if rows else None

    def in_states(self, states: Iterable[RipState]) -> list[Rip]:
        """Newest first."""
        wanted = json.dumps(sorted(states))
        rows = self._database.rows(
            "SELECT * FROM rips WHERE state IN (SELECT value FROM json_each(?)) "
            "ORDER BY id DESC",
            wanted,
        )
        return [_rip(row) for row in rows]

    def folders_of(self, disc_id: str) -> list[str]:
        """Where earlier rips of this disc went in the library. Newest first."""
        rows = self._database.rows(
            "SELECT folder FROM rips WHERE disc_id = ? AND state IN (?, ?) "
            "AND folder IS NOT NULL ORDER BY id DESC",
            disc_id,
            RipState.FINISHED,
            RipState.KEPT,
        )
        return [row["folder"] for row in rows]

    def ended(self) -> list[Entry]:
        """Newest first."""
        rows = self._database.rows(
            "SELECT id, state, title, artist FROM rips WHERE state != ? "
            "ORDER BY ended_at DESC, id DESC",
            RipState.RIPPING,
        )
        return [
            Entry(row["id"], RipState(row["state"]), row["title"], row["artist"])
            for row in rows
        ]

    def save_log(self, rip_id: int, log: str) -> None:
        with self._database.change() as db:
            db.execute("INSERT OR REPLACE INTO rip_logs VALUES (?, ?)", (rip_id, log))

    def log(self, rip_id: int) -> str | None:
        rows = self._database.rows("SELECT log FROM rip_logs WHERE rip_id = ?", rip_id)
        return str(rows[0]["log"]) if rows else None

    def remove(self, rip_ids: Iterable[int]) -> None:
        """The records and their logs. Nothing else."""
        ids = [(rip_id,) for rip_id in rip_ids]
        with self._database.change() as db:
            db.executemany("DELETE FROM rip_logs WHERE rip_id = ?", ids)
            db.executemany("DELETE FROM rips WHERE id = ?", ids)

    def on_cards(self) -> list[Rip]:
        rows = self._database.rows("SELECT * FROM rips WHERE on_card = 1 ORDER BY id")
        return [_rip(row) for row in rows]

    @staticmethod
    def _values(rip: Rip) -> dict[str, object]:
        values = rip.model_dump(
            mode="json", exclude={"id", "started_at", "ended_at", *_JSON}
        )
        saved = rip.model_dump(mode="json", include=set(_JSON))
        return values | {name: json.dumps(saved[name]) for name in _JSON}
