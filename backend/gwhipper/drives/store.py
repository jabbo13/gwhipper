"""Saved drives."""

from sqlite3 import Row

from gwhipper.database import Database
from gwhipper.drives.model import DriveSettings, DriveType, DriveView, SavedDrive


def _saved(row: Row) -> SavedDrive:
    defeats_cache = row["defeats_cache"]
    return SavedDrive(
        id=row["id"],
        vendor=row["vendor"],
        model=row["model"],
        revision=row["revision"],
        serial=row["serial"],
        port=row["port"],
        settings=DriveSettings(
            name=row["name"],
            location=row["location"],
            type=DriveType(row["type"]) if row["type"] else None,
            read_offset=row["read_offset"],
        ),
        defeats_cache=None if defeats_cache is None else bool(defeats_cache),
    )


class DriveStore:
    def __init__(self, database: Database) -> None:
        self._database = database

    def all(self) -> list[SavedDrive]:
        rows = self._database.rows(
            "SELECT * FROM drives ORDER BY position NULLS LAST, added_at, rowid"
        )
        return [_saved(row) for row in rows]

    def save(self, drive: DriveView, settings: DriveSettings) -> None:
        with self._database.change() as db:
            db.execute(
                """
                INSERT INTO drives (id, vendor, model, revision, serial, port,
                                    name, location, type, read_offset)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO UPDATE SET
                    revision = excluded.revision, port = excluded.port,
                    name = excluded.name, location = excluded.location,
                    type = excluded.type, read_offset = excluded.read_offset
                """,
                (
                    drive.id,
                    drive.vendor,
                    drive.model,
                    drive.revision,
                    drive.serial,
                    drive.port,
                    settings.name,
                    settings.location,
                    settings.type,
                    settings.read_offset,
                ),
            )

    def set_defeats_cache(self, drive_id: str, defeats: bool) -> None:
        with self._database.change() as db:
            db.execute(
                "UPDATE drives SET defeats_cache = ? WHERE id = ?",
                (int(defeats), drive_id),
            )

    def set_port(self, drive_id: str, port: str) -> None:
        """Remember where a drive is now, to tell it from one with its serial."""
        with self._database.change() as db:
            db.execute("UPDATE drives SET port = ? WHERE id = ?", (port, drive_id))

    def set_order(self, drive_ids: list[str]) -> None:
        """Put these drives first, in this order."""
        with self._database.change() as db:
            db.execute("UPDATE drives SET position = NULL")
            db.executemany(
                "UPDATE drives SET position = ? WHERE id = ?",
                list(enumerate(drive_ids)),
            )

    def remove(self, drive_id: str) -> bool:
        with self._database.change() as db:
            result = db.execute("DELETE FROM drives WHERE id = ?", (drive_id,))
            return result.rowcount > 0
