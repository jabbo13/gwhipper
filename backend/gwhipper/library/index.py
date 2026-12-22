"""Finds albums that may already be in the music library.

Reads only the names of folders. Never opens, changes or moves anything.
"""

import os
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from gwhipper.metadata.model import Release

# Deep enough for "FLAC/A/Artist/Album/Disc 1".
_DEEPEST = 5
_BRACKETS = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}")
_YEAR_FIRST = re.compile(r"^\s*(19|20)\d\d\s*[-\u2013\u2014_.]\s*")
_YEAR_LAST = re.compile(r"\s*[-\u2013\u2014_.,]\s*(19|20)\d\d\s*$")
_EDITION = re.compile(
    r"[\s\-\u2013\u2014_:,]+(the )?((\d+(st|nd|rd|th) )?anniversary|bonus track|"
    r"collector'?s|deluxe|expanded|limited|special|remaster(ed)?|flac)"
    r"([\s_]+(edition|version))?\s*$",
    re.IGNORECASE,
)
_DISC_FOLDER = re.compile(r"^\W*(?:disc|disk|cd)[\s\-_#.]*0*(\d{1,3})\b", re.IGNORECASE)
_DISC_IN_NAME = re.compile(
    r"[\s\-\u2013\u2014_,(\[]+(?:disc|disk|cd)[\s\-_#.]*0*(\d{1,3})\b[^()\[\]]*[)\]]?",
    re.IGNORECASE,
)
_VARIOUS = {"variousartists", "various", "va", "compilations"}


def _letters(text: str) -> str:
    """Only letters and numbers, so that "AC/DC" and "ac_dc" are the same."""
    text = unicodedata.normalize("NFKD", text.replace("&", " and ")).casefold()
    return "".join(c for c in text if c.isalnum())


def _artist(name: str) -> str:
    name = name.strip()
    name = re.sub(r"(?i)^the\s+(?=\S)|,\s*the$", "", name)
    found = _letters(name)
    return "various" if found in _VARIOUS else found


def _album(name: str) -> str:
    """Without the year, edition and notes, as long as something is left."""
    for extra in (_BRACKETS, _YEAR_FIRST, _YEAR_LAST, _EDITION):
        shorter = extra.sub(" ", name)
        if _letters(shorter):
            name = shorter
    return _letters(name)


@dataclass(frozen=True)
class _Found:
    folder: str
    disc: int | None  # None if its name doesn't say


class LibraryIndex:
    def __init__(self, top: Path) -> None:
        self._top = top
        self._albums: dict[tuple[str, str], list[_Found]] = defaultdict(list)

    def add(self, parts: tuple[str, ...]) -> None:
        """Note every album that this folder could be."""
        folder, disc = "/".join(parts), None
        if len(parts) > 1 and (number := _DISC_FOLDER.match(parts[-1])):
            disc, parts = int(number[1]), parts[:-1]
        elif number := _DISC_IN_NAME.search(parts[-1]):
            disc = int(number[1])
            parts = (*parts[:-1], _DISC_IN_NAME.sub(" ", parts[-1]))
        *above, name = parts
        pairs = [(above[-1], name)] if above else []
        pieces = re.split(r"\s+[-\u2013\u2014]\s+", name)
        for n in range(1, len(pieces)):
            pairs.append((" - ".join(pieces[:n]), " - ".join(pieces[n:])))
        for artist, title in pairs:
            key = (_artist(artist), _album(title))
            if all(key):
                self._albums[key].append(_Found(folder, disc))

    def find(self, release: Release) -> str | None:
        """The folder that may already hold this disc."""
        title = _album(release.title)
        artists = {_artist(release.artist), _artist(release.sort_artist)} - {""}
        if release.various:
            artists.add("various")
        found = [
            album
            for artist in sorted(artists)
            for album in self._albums.get((artist, title), [])
            if (self._top / album.folder).is_dir()
        ]
        numbered = [album for album in found if album.disc is not None]
        if release.disc_total > 1 and numbered:
            found = [a for a in numbered if a.disc == release.disc_number]
        elif numbered:
            found = numbered
        return found[0].folder if found else None


def read_library(top: Path) -> LibraryIndex:
    """May take a while, for a large library on a slow disk."""
    index = LibraryIndex(top)
    seen: set[tuple[int, int]] = set()

    def look(folder: Path, parts: tuple[str, ...]) -> None:
        status = folder.stat()
        this = (status.st_dev, status.st_ino)
        if this in seen:
            return  # a link to a folder that was already read
        seen.add(this)
        if parts:
            index.add(parts)
        if len(parts) == _DEEPEST:
            return
        with os.scandir(folder) as entries:
            names = [
                entry.name
                for entry in entries
                if not entry.name.startswith(".") and entry.is_dir()
            ]
        for name in sorted(names):
            try:
                look(folder / name, (*parts, name))
            except OSError:
                continue

    look(top, ())
    return index
