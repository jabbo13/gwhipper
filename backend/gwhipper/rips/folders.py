"""The music library and gwhipper's own folders. Nothing here overwrites a file."""

import errno
import logging
import os
import shutil
import threading
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

log = logging.getLogger(__name__)

# A whole CD as it is read, plus the finished files.
SPACE_NEEDED = 2 * 1024**3
# What whipper calls the folder it works in. It gets its real name afterwards.
ALBUM = "album"
# Another program, such as an antivirus, may have a new file open for a moment.
_WAITS_TO_DELETE = (0.1, 0.3, 0.6, 1.0, 2.0)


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
    def __init__(self, root: Path, library: Path | None = None) -> None:
        self.working = root / "working"
        self.library = library or root / "finished"
        self.failed = root / "failed"
        self.unknown = root / "unknown"  # finished, but without names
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
        for folder in (self.working, self.library, self.failed, self.unknown):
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
        for wait in (*_WAITS_TO_DELETE, None):
            if not place.exists():
                return
            try:
                shutil.rmtree(place)
            except OSError:
                if wait is None:
                    raise
                time.sleep(wait)

    def clean_up(self, rip_id: int) -> None:
        """Like "discard", for a rip whose result doesn't depend on it.

        gwhipper tries again when it starts.
        """
        try:
            self.discard(rip_id)
        except OSError as error:
            log.warning("Rip %d left files in the working folder: %s", rip_id, error)

    def leftovers(self) -> list[int]:
        """The rips that have something in the working folder."""
        if not self.working.is_dir():
            return []
        names = [place.name for place in self.working.glob("rip-*")]
        numbers = [name.removeprefix("rip-") for name in names]
        return [int(n) for n in numbers if n.isascii() and n.isdigit()]

    def has_work(self, rip_id: int) -> bool:
        return self._album(rip_id) is not None

    def _album(self, rip_id: int) -> Path | None:
        """The folder whipper made. Before milestone 5 it was a level deeper."""
        files = self._place(rip_id) / "files"
        for folder in (files / ALBUM, *sorted(files.glob("*/*"))):
            if folder.is_dir() and any(folder.glob("*.flac")):
                return folder
        return None

    def _done(self, known: bool) -> Path:
        """Where a rip goes that is finished or kept."""
        return self.library if known else self.unknown

    def finish(
        self, rip_id: int, wanted: str, known: bool, incomplete: bool = False
    ) -> str | None:
        return self._collect(rip_id, self._done(known), wanted, incomplete)

    def set_aside(self, rip_id: int, wanted: str) -> str | None:
        return self._collect(rip_id, self.failed, wanted)

    def _collect(
        self, rip_id: int, target: Path, wanted: str, incomplete: bool = False
    ) -> str | None:
        """Move a rip out of the working folder. None if there was no music."""
        album = self._album(rip_id)
        name = None
        if album:
            for unfinished in album.glob("*.part"):
                unfinished.unlink()
            name = self._move(album, target, wanted, incomplete)
        self.clean_up(rip_id)
        return name

    def keep(self, folder: str, wanted: str, known: bool, incomplete: bool) -> str:
        """Move a failed rip where finished ones go, marked if tracks are missing."""
        source = self._inside(self.failed, folder)
        name = self._move(source, self._done(known), wanted, incomplete)
        self._tidy(source.parent, self.failed)
        return name

    def delete(self, folder: str) -> None:
        source = self._inside(self.failed, folder)
        if source.exists():
            shutil.rmtree(source)
        self._tidy(source.parent, self.failed)

    def in_library(self, folder: str) -> bool:
        """Is this rip still where gwhipper put it?"""
        try:
            return self._inside(self.library, folder).is_dir()
        except (OSError, ValueError):
            return False

    def track(
        self,
        rip_id: int,
        folder: str | None,
        place: Path,
        number: int,
        name: str | None,
    ) -> Path | None:
        """The music file of one track. Its name isn't known for the oldest rips."""
        # Without a folder, it couldn't be moved.
        album = self._inside(place, folder) if folder else self._album(rip_id)
        if not album or not album.is_dir():
            return None
        start = f"{number:02d}. "
        found = [
            file
            for file in album.iterdir()
            if file.suffix == ".flac"
            and (file.name == name if name else file.name.startswith(start))
        ]
        if len(found) != 1 or found[0].is_symlink() or not found[0].is_file():
            return None
        return found[0]

    def _inside(self, root: Path, folder: str) -> Path:
        """People may use links in their own library. gwhipper's folders have none."""
        parts = PurePosixPath(folder).parts
        if not parts or PurePosixPath(folder).is_absolute() or ".." in parts:
            raise ValueError("Not a folder of a rip")
        source = root.joinpath(*parts)
        linked = source.resolve() != root.resolve().joinpath(*parts)
        if linked and root != self.library:
            raise ValueError("Not a folder of a rip")
        return source

    @staticmethod
    def _tidy(folder: Path, top: Path) -> None:
        """Remove folders such as an artist's, once nothing is left in them."""
        while folder != top:
            try:
                folder.rmdir()
            except OSError:
                return
            folder = folder.parent

    def _move(self, source: Path, target: Path, wanted: str, incomplete: bool) -> str:
        """Returns the name it got, which has a number if the wanted one is taken."""
        with self._moving:
            place = self._inside(target, wanted)
            existing = place.parent
            while not existing.exists():
                existing = existing.parent
            place.parent.mkdir(parents=True, exist_ok=True)
            first = place.name + (" (incomplete)" if incomplete else "")
            name, number = first, 1
            while os.path.lexists(place.with_name(name)):
                number += 1
                name = f"{first} ({number})"
            place = place.with_name(name)
            try:
                try:
                    source.rename(place)
                except OSError as error:
                    if error.errno != errno.EXDEV:
                        raise
                    self._copy(source, place)
            except BaseException:
                self._tidy(place.parent, existing)  # only what was made just now
                raise
            return place.relative_to(target).as_posix()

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
