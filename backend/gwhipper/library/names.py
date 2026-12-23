"""What the folders and files of a rip are called.

Patterns use whipper's own codes, such as %A for the release artist. gwhipper fills in
the folder. whipper fills in the names of the files, because it also writes them in its
cue sheet.
"""

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from gwhipper.metadata.model import Release
from gwhipper.settings import Arrangement, NamingSettings

_ALBUM_CODES = "ABCDIMNRSTXcdrxy"
_TRACK_CODES = _ALBUM_CODES + "anst"
_CODE = re.compile(r"%(.?)", re.DOTALL)
_WINDOWS_REFUSES = re.compile(r'[\x00-\x1f\x7f"*:<>?\\|]')
_WINDOWS_KEEPS = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")
# File systems allow 255 bytes. This leaves room for " (incomplete) (2)".
_LONGEST = 200

_FOLDERS = {
    Arrangement.ARTIST_ALBUM_YEAR: "%A/%D (%y)",
    Arrangement.ARTIST_ALBUM: "%A/%D",
    Arrangement.WHIPPER: "%r/%A - %d",
}


class Names(BaseModel):
    """Where one rip goes, and the pattern for its files."""

    model_config = ConfigDict(frozen=True)

    folder: str
    files: str


class Problem(StrEnum):
    """Why a pattern can't work. The page explains each one."""

    EMPTY = "empty"
    UNKNOWN_CODE = "unknown_code"
    BAD_CHARACTER = "bad_character"
    BAD_FOLDER = "bad_folder"
    NO_FOLDERS = "no_folders"
    NEEDS_ALBUM = "needs_album"
    NEEDS_TRACK = "needs_track"


def _problem(pattern: str, codes: str) -> Problem | None:
    if not pattern.strip():
        return Problem.EMPTY
    if any(not code or code not in codes for code in _CODE.findall(pattern)):
        return Problem.UNKNOWN_CODE
    if _WINDOWS_REFUSES.search(pattern):
        return Problem.BAD_CHARACTER
    return None


def problem_with(settings: NamingSettings) -> tuple[str, Problem] | None:
    """The first field that can't be used, and why."""
    if settings.arrangement is not Arrangement.CUSTOM:
        return None
    problem = _problem(settings.folder, _ALBUM_CODES)
    if not problem:
        parts = settings.folder.split("/")
        if any(not part.strip() or part.strip().startswith(".") for part in parts):
            problem = Problem.BAD_FOLDER
        elif not {"%D", "%d", "%I"} & set(re.findall("%.", settings.folder)):
            problem = Problem.NEEDS_ALBUM
    if problem:
        return "folder", problem
    problem = _problem(settings.files, _TRACK_CODES)
    if not problem and "/" in settings.files:
        problem = Problem.NO_FOLDERS
    if not problem and "%t" not in settings.files:
        problem = Problem.NEEDS_TRACK
    return ("files", problem) if problem else None


def album_values(release: Release, disc_id: str) -> dict[str, str]:
    """What each of whipper's codes stands for."""
    year = release.date[:4]
    title = release.title + (f" ({release.comment})" if release.comment else "")
    return {
        "A": release.artist,
        "S": release.sort_artist or release.artist,
        "D": release.title,
        "d": title,
        "c": release.comment,
        "B": release.barcode,
        "C": ", ".join(release.catalog_numbers),
        "I": disc_id,
        "M": str(release.disc_total),
        "N": str(release.disc_number),
        "T": release.disc_title,
        "R": release.kind or "Unknown",
        "r": (release.kind or "Unknown").lower(),
        "x": "flac",
        "X": "FLAC",
        "y": year if re.fullmatch(r"\d{4}", year) and year != "0000" else "",
    }


def _without_gaps(pattern: str, values: dict[str, str]) -> str:
    """Take out codes that stand for nothing, with the brackets or dash around them."""
    for code, value in values.items():
        if value or f"%{code}" not in pattern:
            continue
        mark = f"%{code}"
        pattern = re.sub(rf" ?(\({mark}\)|\[{mark}\]|\{{{mark}\}})", "", pattern)
        pattern = re.sub(rf"{mark}\s*[-\u2013\u2014_.,]\s*", "", pattern)
        pattern = re.sub(rf"\s*[-\u2013\u2014_.,]?\s*{mark}", "", pattern)
    return pattern


def fill_in(pattern: str, values: dict[str, str], windows: bool) -> str:
    """The same as whipper does it. Values can't add folders."""

    def value(code: re.Match[str]) -> str:
        text = values[code[1]]
        text = "_" + text[1:] if text.startswith(".") else text
        text = re.sub(r"[/\x00]", "_", text)
        return _WINDOWS_REFUSES.sub("_", text) if windows else text

    return _CODE.sub(value, pattern)


def folder_name(name: str, windows: bool) -> str:
    """Safe as the name of one folder."""
    name = re.sub(r"[/\x00-\x1f\x7f]", "_", name).strip()
    name = name.encode()[:_LONGEST].decode(errors="ignore").strip()
    if windows:
        name = name[:-1] + "_" if name.endswith(".") else name
        name = f"{name}_" if _WINDOWS_KEEPS.fullmatch(name) else name
    return "_" + name[1:] if name.startswith(".") else name or "_"


def _patterns(release: Release, settings: NamingSettings) -> tuple[str, str]:
    files = "%t. %a - %n" if release.various else "%t. %n"
    if settings.arrangement is Arrangement.CUSTOM and not problem_with(settings):
        return settings.folder, settings.files
    if settings.arrangement is Arrangement.WHIPPER:
        files = "%t. %a - %n"
    usual = _FOLDERS[Arrangement.ARTIST_ALBUM_YEAR]
    return _FOLDERS.get(settings.arrangement, usual), files


def name_rip(release: Release, disc_id: str, settings: NamingSettings) -> Names:
    values = album_values(release, disc_id)
    folder, files = _patterns(release, settings)
    if release.disc_total > 1 and "%N" not in folder:
        folder += "/Disc %N"
    windows = settings.windows_names
    parts = [
        folder_name(fill_in(part, values, windows), windows)
        for part in _without_gaps(folder, values).split("/")
        if part.strip()
    ]
    files = _without_gaps(files, values).strip()
    if _may_lose_number(files, release, disc_id, windows):
        files = f"%t. {files}"
    return Names(folder="/".join(parts), files=files)


def _may_lose_number(files: str, release: Release, disc_id: str, windows: bool) -> bool:
    """Names that are too long lose their end. Without its number, a track could get
    the same name as another."""
    start = files[: files.index("%t") + 2]
    return any(
        len(fill_in(start, _track_values(release, disc_id, track), windows).encode())
        > _LONGEST
        for track in ((0, t.title, t.artist, t.artist) for t in release.tracks)
    )


def disc_file(release: Release) -> str:
    """What the cue sheet, playlist and log are called."""
    title = album_values(release, "")["d"] + _disc_words(release)
    return folder_name(f"{release.artist} - {title}", windows=True)


def _disc_words(release: Release) -> str:
    """whipper adds this in the names of files."""
    if release.disc_total < 2:
        return ""
    return f" (Disc {release.disc_number} of {release.disc_total})"


def _track_values(
    release: Release, disc_id: str, track: tuple[int, str, str, str]
) -> dict[str, str]:
    number, title, artist, sort_artist = track
    values = album_values(release, disc_id)
    values["d"] += _disc_words(release)
    return values | {"t": f"{number:02d}", "n": title, "a": artist, "s": sort_artist}


def track_file(
    pattern: str,
    release: Release,
    disc_id: str,
    windows: bool,
    track: tuple[int, str, str, str],
) -> str:
    """The name of a music file, without ".flac". A track is its number, title, artist
    and artist for sorting."""
    values = _track_values(release, disc_id, track)
    return folder_name(fill_in(pattern, values, windows), windows)


def name_unknown(disc_id: str) -> Names:
    """Discs without a release. These are whipper's own names."""
    return Names(
        folder=folder_name(f"Unknown Artist - {disc_id}", True), files="%t. %n"
    )


_EXAMPLES = {
    "album": (
        Release(
            id="",
            title="Paper Moons",
            artist="Ida Vance",
            sort_artist="Vance, Ida",
            kind="Album",
            date="2014-03-08",
            catalog_numbers=("TW 014",),
            barcode="4012345678901",
        ),
        ("First Light", "Ida Vance", "Vance, Ida"),
    ),
    "several_discs": (
        Release(
            id="",
            title="Night Ferry",
            artist="Oren Vale",
            sort_artist="Vale, Oren",
            kind="Album",
            date="2009",
            catalog_numbers=("LR 0417",),
            barcode="4098765432109",
            disc_number=2,
            disc_total=2,
        ),
        ("Lanterns", "Oren Vale", "Vale, Oren"),
    ),
    "compilation": (
        Release(
            id="",
            title="Harbour Songs",
            artist="Various Artists",
            various=True,
            kind="Compilation",
            date="2016-11",
            catalog_numbers=("NL 88",),
            barcode="4011223344556",
        ),
        ("Low Season", "Sable & Finch", "Sable & Finch"),
    ),
}


def examples(settings: NamingSettings) -> dict[str, str]:
    """What rips would be called, for the preview."""
    shown = {}
    for kind, (release, (title, artist, sort_artist)) in _EXAMPLES.items():
        disc_id = "MFr3Z.h6OFIgoi0cOBukNENz0PE-"
        names = name_rip(release, disc_id, settings)
        track = (1, title, artist, sort_artist)
        file = track_file(names.files, release, disc_id, settings.windows_names, track)
        shown[kind] = f"{names.folder}/{file}.flac"
    return shown
