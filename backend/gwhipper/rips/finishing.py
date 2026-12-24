"""Names and tags the files of a rip that whipper ripped without names.

whipper only uses a release that has the CD's disc ID. For any other CD, this does
afterwards what whipper would have done. Doing it twice does no harm.
"""

import os
import re
import struct
from collections.abc import Mapping
from pathlib import Path

from mutagen import MutagenError
from mutagen.flac import FLAC, Picture

from gwhipper.library.names import disc_file, track_file
from gwhipper.metadata.model import Release, ReleaseTrack
from gwhipper.settings import CoverArt

COVER = "cover.jpg"
_FRONT_COVER = 3
_NUMBER = re.compile(r"(\d\d)\. ")  # whipper was told to start names with it
_WITH_NAMES = (".cue", ".m3u")  # these mention the music files
_BESIDE = (*_WITH_NAMES, ".log", ".toc")
_HIDDEN_TRACK = "Hidden Track One Audio"  # whipper's name for it


def shown_track(release: Release, number: int) -> ReleaseTrack:
    """A track with whipper's own names for what is missing."""
    if number == 0:
        return ReleaseTrack(title=_HIDDEN_TRACK, artist=release.artist)
    known = release.tracks[number - 1 : number]
    track = known[0] if known else ReleaseTrack(title="", artist="")
    title = track.title or f"Unknown Track {number}"
    artist = track.artist or "Unknown Artist"
    return track.model_copy(update={"title": title, "artist": artist})


def _tags(release: Release, disc_id: str, number: int) -> dict[str, list[str]]:
    track = shown_track(release, number)
    tags = {
        "ALBUMARTIST": [release.artist],
        "ARTIST": [track.artist],
        "TITLE": [track.title],
        "ALBUM": [release.title],
        "TRACKNUMBER": [str(number)],
        "TRACKTOTAL": [str(len(release.tracks))],
        "DISCTOTAL": [str(release.disc_total)],
        "DISCNUMBER": [str(release.disc_number)],
    }
    if release.date:
        tags["DATE"] = [release.date]
    if number > 0:
        tags["MUSICBRAINZ_DISCID"] = [disc_id]
        for name, values in (release.tags | track.tags).items():
            tags[name] = list(values)
    return tags


def _jpeg_size(image: bytes) -> tuple[int, int]:
    """Width and height, which some players want to know. (0, 0) if it's unclear."""
    at = 2
    while at + 9 <= len(image) and image[at] == 0xFF:
        kind, length = image[at + 1], int.from_bytes(image[at + 2 : at + 4])
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", image[at + 5 : at + 9])
            return width, height
        at += 2 + length
    return 0, 0


def _picture(image: bytes) -> Picture:
    picture = Picture()
    picture.type = _FRONT_COVER
    picture.mime = "image/jpeg"
    picture.data = image
    picture.width, picture.height = _jpeg_size(image)
    return picture


def _open(path: Path) -> FLAC:
    try:
        return FLAC(path)
    except MutagenError as error:
        raise OSError(f"{path.name} couldn't be read: {error}") from error


def _save(file: FLAC, path: Path) -> None:
    try:
        file.save()
    except MutagenError as error:
        raise OSError(f"{path.name} couldn't be tagged: {error}") from error


def _music(album: Path) -> dict[int, Path]:
    """The music files by track number, whether or not they already have their names."""
    found = {}
    for path in sorted(album.glob("*.flac")):
        if path.is_symlink():
            continue
        tagged: list[str] = _open(path).get("TRACKNUMBER") or [""]
        by_name = _NUMBER.match(path.name)
        if tagged[0].isdecimal():
            found[int(tagged[0])] = path
        elif by_name:
            found[int(by_name[1])] = path
    return found


def _replace_names(path: Path, names: Mapping[str, str]) -> None:
    """Change the music files that a cue sheet or playlist mentions."""
    before = path.read_bytes().decode(errors="surrogateescape")
    lines = before.split("\n")
    for n, line in enumerate(lines):
        for old, new in names.items():
            if line in (old, f'FILE "{old}" WAVE') or (
                line.startswith("#EXTINF:") and line.endswith(f",{old}")
            ):
                lines[n] = line[: line.index(old)] + new + line.partition(old)[2]
                break
    after = "\n".join(lines)
    if after != before:
        partial = path.with_name(f"{path.name}.part")
        partial.write_bytes(after.encode(errors="surrogateescape"))
        partial.replace(path)


def name_files(
    album: Path,
    release: Release,
    disc_id: str,
    pattern: str,
    windows: bool,
) -> dict[int, str]:
    """Returns the new name of each track's file."""
    music = _music(album)
    names = {}
    for number, path in music.items():
        file = _open(path)
        for name, values in _tags(release, disc_id, number).items():
            file[name] = values
        _save(file, path)
        track = shown_track(release, number)
        words = (number, track.title, track.artist, track.artist)
        name = track_file(pattern, release, disc_id, windows, words)
        names[number] = f"{name}.flac"

    changed = {path.name: names[n] for n, path in music.items()}
    # These come first. If gwhipper stops halfway, the next time completes it.
    for kind in _WITH_NAMES:
        for path in album.glob(f"*{kind}"):
            _replace_names(path, changed)
    _rename(album, changed)
    beside = {
        path.name: disc_file(release) + kind
        for kind in _BESIDE
        for path in list(album.glob(f"*{kind}"))[:1]
    }
    _rename(album, beside)
    return names


def add_cover(album: Path, cover_art: CoverArt, cover: bytes) -> None:
    if cover_art in (CoverArt.COMPLETE, CoverArt.EMBED):
        for path in _music(album).values():
            file = _open(path)
            file.clear_pictures()
            file.add_picture(_picture(cover))
            _save(file, path)
    if cover_art in (CoverArt.COMPLETE, CoverArt.FILE):
        (album / COVER).write_bytes(cover)


def has_cover(album: Path) -> bool:
    if (album / COVER).is_file():
        return True
    music = list(_music(album).values())
    return bool(music) and bool(_open(music[0]).pictures)


def _rename(album: Path, names: Mapping[str, str]) -> None:
    """Never onto another file."""
    for old, new in names.items():
        if old == new:
            continue
        if os.path.lexists(album / new):
            raise OSError(f"{new} is already there")
        (album / old).rename(album / new)
