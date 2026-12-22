"""The working, finished and failed folders. Nothing here overwrites a file."""

import errno
import os
import shutil
import threading
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

# A whole CD as it is read, plus the finished files.
SPACE_NEEDED = 2 * 1024**3


class FolderProblem(StrEnum):
    MISSING = "missing"
    NOT_WRITABLE = "not_writable"
    FULL = "full"


@dataclass(frozen=True)
class Workplace:
    """Where one rip does its work."""

    files: Path
    temporary: Path
    settings: Path


class Folders:
    def __init__(self, root: Path) -> None:
        self.working = root / "working"
        self.finished = root / "finished"
        self.failed = root / "failed"
        self._moving = threading.Lock()

    def check(self, folder: Path) -> tuple[FolderProblem | None, int]:
        """What is wrong with a folder, if anything, and its free space."""
        try:
            folder.mkdir(parents=True, exist_ok=True)
            test = folder / f".gwhipper-{os.getpid()}-{threading.get_ident()}"
            test.touch()
            test.unlink()
            free = shutil.disk_usage(folder).free
        except FileNotFoundError:
            return FolderProblem.MISSING, 0
        except OSError as error:
            if error.errno == errno.ENOSPC:
                return FolderProblem.FULL, 0
            return FolderProblem.NOT_WRITABLE, 0
        return (FolderProblem.FULL if free < SPACE_NEEDED else None), free

    def problem(self) -> FolderProblem | None:
        """The first reason why a rip can't start."""
        for folder in (self.working, self.finished, self.failed):
            found, _ = self.check(folder)
            if found:
                return found
        return None

    def _place(self, rip_id: int) -> Path:
        return self.working / f"rip-{rip_id:d}"

    def prepare(self, rip_id: int) -> Workplace:
        self.discard(rip_id)
        parts = self.prepared(rip_id)
        for folder in (parts.files, parts.temporary, parts.settings):
            folder.mkdir(parents=True)
        return parts

    def prepared(self, rip_id: int) -> Workplace:
        place = self._place(rip_id)
        return Workplace(place / "files", place / "temporary", place / "settings")

    def discard(self, rip_id: int) -> None:
        """Delete everything a rip was working on."""
        place = self._place(rip_id)
        if place.exists():
            shutil.rmtree(place)

    def has_work(self, rip_id: int) -> bool:
        return self._album(rip_id) is not None

    def _album(self, rip_id: int) -> Path | None:
        """The folder whipper made, such as "album/Artist - Title"."""
        found = (self._place(rip_id) / "files").glob("*/*")
        for folder in sorted(found):
            if folder.is_dir() and any(folder.glob("*.flac")):
                return folder
        return None

    def finish(self, rip_id: int) -> str | None:
        return self._collect(rip_id, self.finished)

    def set_aside(self, rip_id: int) -> str | None:
        return self._collect(rip_id, self.failed)

    def _collect(self, rip_id: int, target: Path) -> str | None:
        """Move a rip out of the working folder. None if there was no music."""
        album = self._album(rip_id)
        name = None
        if album:
            for unfinished in album.glob("*.part"):
                unfinished.unlink()
            name = self._move(album, target, album.parent.name)
        self.discard(rip_id)
        return name

    def keep(self, folder: str, incomplete: bool) -> str:
        """Move a failed rip to the finished folder. Its name says if tracks are missing."""
        source = self._inside_failed(folder)
        mark = " (incomplete)" if incomplete else ""
        name = self._move(source, self.finished, source.parent.name, mark)
        self._tidy(source.parent)
        return name

    def delete(self, folder: str) -> None:
        source = self._inside_failed(folder)
        if source.exists():
            shutil.rmtree(source)
        self._tidy(source.parent)

    def _inside_failed(self, folder: str) -> Path:
        parts = PurePosixPath(folder).parts
        if len(parts) != 2 or {"..", "/"} & set(parts):
            raise ValueError("Not a folder of a failed rip")
        source = self.failed.joinpath(*parts)
        if source.resolve() != self.failed.resolve().joinpath(*parts):
            raise ValueError("Not a folder of a failed rip")
        return source

    def _tidy(self, parent: Path) -> None:
        """Remove a folder such as "album" once nothing is left in it."""
        try:
            parent.rmdir()
        except OSError:
            return

    def _move(self, source: Path, target: Path, kind: str, mark: str = "") -> str:
        with self._moving:
            parent = target / kind
            parent.mkdir(parents=True, exist_ok=True)
            wanted = source.name + mark
            name, number = wanted, 1
            while os.path.lexists(parent / name):
                number += 1
                name = f"{wanted} ({number})"
            try:
                source.rename(parent / name)
            except OSError as error:
                if error.errno != errno.EXDEV:
                    raise
                self._copy(source, parent / name)
            return f"{kind}/{name}"

    @staticmethod
    def _copy(source: Path, target: Path) -> None:
        """For a folder on another disk. The name appears once all of it is there."""
        partial = target.with_name(f".gwhipper-{os.getpid()}-partial")
        shutil.rmtree(partial, ignore_errors=True)
        try:
            for folder, _, files in source.walk():
                copy = partial / folder.relative_to(source)
                copy.mkdir()
                for name in files:
                    shutil.copyfile(folder / name, copy / name, follow_symlinks=False)
            partial.rename(target)
        except BaseException:
            shutil.rmtree(partial, ignore_errors=True)
            raise
        shutil.rmtree(source)
