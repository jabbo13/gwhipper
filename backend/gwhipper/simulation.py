"""Pretend discs and releases, for development, automated tests and demo mode."""

import hashlib
import json
import re
import sys
import uuid
import zlib
from dataclasses import dataclass, field, replace
from enum import StrEnum

from gwhipper.discs.toc import SECTORS_PER_SECOND, Toc, TocTrack
from gwhipper.library.names import album_values
from gwhipper.metadata.model import Found, Release, ReleaseTrack
from gwhipper.metadata.musicbrainz import LookupFailed

_COLORS = [
    ("#e4572e", "#ffe6c7", "#2b2140"),
    ("#0f3d63", "#f2b441", "#e9e3d2"),
    ("#f3a6b8", "#5b2a3c", "#fdf0f2"),
    ("#8fb8de", "#f7f4ec", "#33517a"),
    ("#1c1b3a", "#e0457b", "#f4c95d"),
    ("#0b7a75", "#d7f2ee", "#f28f3b"),
]
_WORDS = [
    "Salt Road",
    "First Boat Out",
    "Low Season",
    "The Breakwater",
    "Tin Whistle Hour",
    "Lanterns",
    "Long Way Down",
    "Ferry Lights",
    "Quiet Machines",
    "Second Kitchen",
    "Rain on Glass",
    "Paper Map",
    "Small Hours",
    "Northbound",
]


class DiscKind(StrEnum):
    ONE_MATCH = "one_match"
    SEVERAL = "several"
    UNKNOWN = "unknown"
    CDR = "cdr"
    SCRATCHED = "scratched"
    OFFLINE = "offline"
    SAME_BARCODE = "same_barcode"  # as one of several releases
    OTHER_BARCODE = "other_barcode"  # than the only release
    OTHER_RELEASES = "other_releases"  # of the album, besides the only match


_ALBUMS: dict[DiscKind, list[tuple[str, str, int]]] = {
    DiscKind.ONE_MATCH: [
        ("Paper Moons", "Ida Vance", 6),
        ("Harbour Lights", "The Low Tides", 11),
        ("Second Spring", "Mara Holt", 10),
        ("Slow Weather", "Elin Marsh", 14),
        ("Field Notes", "Juniper Hall", 10),
    ],
    DiscKind.SEVERAL: [("Night Ferry", "Tomas Reyes Quartet", 8)],
    DiscKind.UNKNOWN: [("Kitchen Tapes", "The Low Tides", 7)],
    DiscKind.CDR: [("Open Water", "Sable & Finch", 6)],
    DiscKind.SCRATCHED: [("Glasshouse", "Oren Vale", 9)],
    DiscKind.OFFLINE: [("Overnight Mail", "The Postals", 9)],
    DiscKind.SAME_BARCODE: [("Evening Tide", "Harriet Cole", 7)],
    DiscKind.OTHER_BARCODE: [("Loose Change", "Mara Holt", 8)],
    DiscKind.OTHER_RELEASES: [("Cellar Door", "Oren Vale", 9)],
}
_EDITIONS = [
    ("2004-03-08", "DE", "Lantern Records", "LR 0417", "4012345678901", ""),
    ("2004-05", "US", "Lantern Records", "LR 0417-2", "012345678905", ""),
    ("2011", "XE", "Northlight", "NL 88", "", "remastered"),
]
# Nobody has added an image of this release, but its release group has one.
_WITHOUT_COVER = str(uuid.uuid5(uuid.NAMESPACE_URL, "Night Ferry/1"))
COVER_FOR_FILES = b"\xff\xd8\xff A pretend cover."
_COUNTRIES = {"DE": "Germany", "US": "United States", "XE": "Europe"}
_SEVERAL = {DiscKind.SEVERAL, DiscKind.SAME_BARCODE, DiscKind.OTHER_RELEASES}
_WITH_BARCODE = {DiscKind.SAME_BARCODE, DiscKind.OTHER_BARCODE}


@dataclass(frozen=True)
class SimulatedDisc:
    kind: DiscKind
    toc: Toc
    releases: tuple[Release, ...]
    # MusicBrainz has these too, but doesn't know that the disc is one of them.
    unlinked: tuple[Release, ...] = ()
    barcode: str = ""  # stored on the disc

    def for_whipper(self, track_seconds: float) -> dict[str, str]:
        """Tells the pretend whipper what is in the drive."""
        found = {
            r.id: {
                "values": album_values(r, self.toc.disc_id),
                "tracks": [t.title for t in r.tracks],
                "cover": r.id != _WITHOUT_COVER,
            }
            for r in self.releases
        }
        several = self.kind is DiscKind.SEVERAL
        details = {
            "id": self.toc.disc_id,
            "tracks": len(self.toc.tracks),
            "releases": found,
            "cdr": self.kind is DiscKind.CDR,
            "unreadable": [4] if self.kind is DiscKind.SCRATCHED else [],
            "mismatched": [2] if several else [],
            "absent": [5] if several else [],
            "track_seconds": track_seconds,
        }
        return {"GWHIPPER_PRETEND": json.dumps(details)}


def _tracks(title: str, count: int) -> list[str]:
    start = len(title) % len(_WORDS)
    names = [_WORDS[(start + n) % len(_WORDS)] for n in range(count - 1)]
    return [title, *names]


def make_disc(kind: DiscKind, turn: int = 0) -> SimulatedDisc:
    albums = _ALBUMS[kind]
    title, artist, count = albums[turn % len(albums)]
    seed = hashlib.sha256(title.encode()).digest()
    starts = [0]
    for n in range(count):
        starts.append(starts[-1] + (150 + seed[n] % 140) * SECTORS_PER_SECOND)
    toc = Toc(tuple(TocTrack(start) for start in starts[:-1]), starts[-1])
    tracks = tuple(
        ReleaseTrack(title=name, artist=artist) for name in _tracks(title, count)
    )
    several = kind in _SEVERAL
    editions = _EDITIONS if several else _EDITIONS[:1]
    releases = tuple(
        Release(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{title}/{number}")),
            group=str(uuid.uuid5(uuid.NAMESPACE_URL, title)),
            title=title,
            artist=artist,
            date=date,
            countries=(_COUNTRIES[country],),
            country_codes=(country,),
            labels=(label,),
            catalog_numbers=(catalog,),
            barcode=barcode,
            packaging="Jewel Case",
            comment=comment,
            tracks=tracks,
        )
        for number, (date, country, label, catalog, barcode, comment) in enumerate(
            editions
        )
    )
    if kind is DiscKind.UNKNOWN:
        return SimulatedDisc(kind, toc, (), releases)
    if kind is DiscKind.OTHER_RELEASES:
        # Someone only added the disc ID to the remastered one.
        return SimulatedDisc(kind, toc, releases[-1:], releases[:-1])
    # The one of the American release, as a drive would read it.
    barcode = "0012345678905" if kind in _WITH_BARCODE else ""
    return SimulatedDisc(kind, toc, releases, barcode=barcode)


def _expanded(release: Release) -> Release:
    """Another edition, with more tracks than the CD."""
    more = tuple(
        ReleaseTrack(title=f"{word} (demo)", artist=release.artist)
        for word in ("Small Hours", "Paper Map", "Northbound")
    )
    changes = {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{release.title}/expanded")),
        "date": "2016",
        "labels": ("Northlight",),
        "catalog_numbers": ("NL 116",),
        "barcode": "",
        "packaging": "Digipak",
        "comment": "expanded",
        "tracks": release.tracks + more,
    }
    return release.model_copy(update=changes)


def _found(release: Release, track_count: int) -> Found:
    return Found(
        **release.model_dump(),
        track_count=len(release.tracks),
        fits=len(release.tracks) == track_count,
        format="CD",
    )


@dataclass
class SimulatedMusicBrainz:
    """Knows only the pretend discs. Never uses the network."""

    _known: dict[str, SimulatedDisc] = field(
        default_factory=lambda: {
            disc.toc.disc_id: disc
            for kind, albums in _ALBUMS.items()
            for disc in (make_disc(kind, n) for n in range(len(albums)))
        }
    )

    _added: set[str] = field(default_factory=set)  # disc IDs

    def _everything(self) -> list[Release]:
        linked = [r for disc in self._known.values() for r in disc.releases]
        unlinked = [r for disc in self._known.values() for r in disc.unlinked]
        return [*linked, *unlinked, *map(_expanded, unlinked)]

    def current(self, disc: SimulatedDisc) -> SimulatedDisc:
        """The disc, and whether someone added it to MusicBrainz in the meantime."""
        if disc.toc.disc_id not in self._added:
            return disc
        return replace(disc, releases=disc.releases + disc.unlinked, unlinked=())

    def link(self, disc: SimulatedDisc) -> None:
        """As if someone just added the disc ID to its release."""
        self._added.add(disc.toc.disc_id)
        self._known[disc.toc.disc_id] = self.current(disc)

    async def search(
        self, barcode: str, artist: str, album: str, track_count: int
    ) -> list[Found]:
        digits = re.sub(r"\D", "", barcode)

        def matches(release: Release) -> bool:
            if digits:
                return release.barcode == digits
            by, name = release.artist.lower(), release.title.lower()
            return all(word in by for word in artist.lower().split()) and all(
                word in name for word in album.lower().split()
            )

        found = [
            _found(release, track_count)
            for release in self._everything()
            if matches(release)
        ]
        return sorted(found, key=lambda disc: not disc.fits)

    async def others(self, group: str, track_count: int) -> list[Found]:
        found = [
            _found(release, track_count)
            for release in self._everything()
            if release.group == group
        ]
        return [disc for disc in found if disc.fits]

    async def release(self, release_id: str, disc_number: int) -> Release | None:
        return next((r for r in self._everything() if r.id == release_id), None)

    def attach_address(self, toc: Toc) -> str:
        """Nobody should add a pretend disc to the real MusicBrainz."""
        return "https://musicbrainz.org/doc/How_to_Add_Disc_IDs"

    async def take_turn(self) -> None:
        return

    def end_turn(self) -> None:
        return

    async def look_up(self, disc_id: str) -> list[Release]:
        disc = self._known.get(disc_id)
        if disc is None:
            return []
        if disc.kind is DiscKind.OFFLINE:
            # It works the second time, so that "Look up again" can be tried.
            self._known[disc_id] = replace(disc, kind=DiscKind.ONE_MATCH)
            raise LookupFailed("simulated")
        return list(disc.releases)


def draw_cover(release_id: str) -> bytes | None:
    """A made-up cover, always the same for the same release or release group."""
    if release_id == _WITHOUT_COVER or not re.fullmatch(r"[0-9a-f-]{36}", release_id):
        return None
    number = zlib.crc32(release_id.encode())
    back, front, low = _COLORS[number % len(_COLORS)]
    shapes = [
        f'<rect y="66" width="100" height="34" fill="{low}"/>'
        f'<circle cx="68" cy="46" r="20" fill="{front}"/>',
        f'<circle cx="50" cy="50" r="33" fill="{front}"/>'
        f'<circle cx="64" cy="42" r="30" fill="{back}"/>',
        f'<path d="M0 100 50 18l50 82z" fill="{front}"/>'
        f'<path d="M34 100 70 44l30 56z" fill="{low}"/>',
    ]
    shape = shapes[number // 7 % len(shapes)]
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        f'<rect width="100" height="100" fill="{back}"/>{shape}</svg>'
    ).encode()


def pretend_command() -> list[str]:
    return [sys.executable, "-m", "gwhipper.whipper.pretend"]
