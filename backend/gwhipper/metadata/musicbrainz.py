"""Looks up discs on MusicBrainz, within its limits.

https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting
"""

import asyncio
import re
import time
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlencode

import httpx

from gwhipper import __version__
from gwhipper.discs.toc import Toc
from gwhipper.metadata.model import Found, Release, ReleaseTrack

# MusicBrainz asks for a contact address here.
USER_AGENT = f"gwhipper/{__version__} (https://github.com/jabbo13/gwhipper)"
_ADDRESS = "https://musicbrainz.org/ws/2/"
_VARIOUS_ARTISTS = "89ad4ac3-39f7-470e-963a-56509c546377"
_INCLUDE = "artist-credits+recordings+release-groups+labels"
_INCLUDE_OTHERS = "artist-credits+labels+media+release-groups"
_INCLUDE_PEOPLE = "+recording-level-rels+work-rels+work-level-rels+artist-rels"
_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# MusicBrainz's numbers for how a recording relates to a work or a person. whipper
# writes the same ones in its tags.
_PERFORMANCE = "a3005666-a872-32c3-ad06-98af558e99b0"
_COMPOSER = "d59d99ea-23d4-4a80-b066-edca32ee158f"
_PERFORMERS = {
    "59054b12-01ac-43ee-a618-285fd397e461",  # instruments
    "0fdbe3c6-7700-4a31-ae54-b53f06ae1cfa",  # vocals
    "628a9658-f54c-4142-b0c0-95f031b544da",
}
_MOST_ASKED, MOST_FOUND = 100, 25
_MOST_PAGES = 10  # of an album's releases. Far more than any album has.
_SECONDS_BETWEEN = 1.1
# The longest real title that is well known has about 450 letters. Anyone can edit
# MusicBrainz, and names much longer than that would only slow everything down.
_LONGEST_TEXT = 1000
# Seconds to wait each time it says it is busy. About a minute in total.
_WAITS = (2, 4, 8, 16, 30)


def _shortened(value: Any) -> Any:
    """The same answer, without text that is far too long to be a name."""
    if isinstance(value, str):
        return value[:_LONGEST_TEXT]
    if isinstance(value, list):
        return [_shortened(item) for item in value]
    if isinstance(value, dict):
        return {key: _shortened(item) for key, item in value.items()}
    return value


class LookupFailed(Exception):
    """MusicBrainz couldn't be reached, or couldn't answer."""


def _credit(credits: Iterable[dict[str, Any]] | None) -> str:
    return "".join(
        f"{c.get('name', '')}{c.get('joinphrase') or ''}" for c in credits or ()
    )


def _sort_credit(credits: Iterable[dict[str, Any]] | None) -> str:
    return "".join(
        f"{(c.get('artist') or {}).get('sort-name') or c.get('name', '')}"
        f"{c.get('joinphrase') or ''}"
        for c in credits or ()
    )


def _kind(group: dict[str, Any] | None) -> str:
    """The most exact type, which is also the one that whipper uses."""
    group = group or {}
    return next(iter(group.get("secondary-types") or ()), "") or (
        group.get("primary-type") or ""
    )


def _unique(values: Iterable[str | None]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(value for value in values if value))


def read_release(data: dict[str, Any], disc_id: str) -> Release | None:
    """Only the medium with this disc ID matters."""
    for medium in data.get("media") or []:
        if any(disc.get("id") == disc_id for disc in medium.get("discs") or ()):
            return _read(data, medium)
    return None


def _ids(credits: Iterable[dict[str, Any]] | None) -> tuple[str, ...]:
    found = ((c.get("artist") or {}).get("id") for c in credits or ())
    return tuple(i for i in found if i)


def _related(
    relations: Iterable[dict[str, Any]] | None, kinds: set[str], to: str
) -> list[dict[str, Any]]:
    return [r[to] for r in relations or () if r.get("type-id") in kinds and r.get(to)]


def _names(people: Iterable[dict[str, Any]]) -> tuple[str, ...]:
    return tuple(sorted({person["name"] for person in people}))


def _track_tags(track: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    """The tags that whipper would write, apart from the names."""
    recording = track.get("recording") or {}
    works = _related(recording.get("relations"), {_PERFORMANCE}, "work")
    composers = [
        person
        for work in works
        for person in _related(work.get("relations"), {_COMPOSER}, "artist")
    ]
    credits = track.get("artist-credit") or recording.get("artist-credit")
    tags = {
        "MUSICBRAINZ_RELEASETRACKID": (track.get("id", ""),),
        "MUSICBRAINZ_TRACKID": (recording.get("id", ""),),
        "MUSICBRAINZ_ARTISTID": _ids(credits),
        "MUSICBRAINZ_WORKID": tuple(sorted({work["id"] for work in works})),
        "COMPOSER": _names(composers),
        "PERFORMER": _names(
            _related(recording.get("relations"), _PERFORMERS, "artist")
        ),
    }
    return {name: values for name, values in tags.items() if any(values)}


def _with_tags(release: Release, data: dict[str, Any], medium: Any) -> Release:
    tags = {
        "MUSICBRAINZ_ALBUMID": (release.id,),
        "MUSICBRAINZ_RELEASEGROUPID": ((data.get("release-group") or {}).get("id"),),
        "MUSICBRAINZ_ALBUMARTISTID": _ids(data.get("artist-credit")),
    }
    tracks = tuple(
        track.model_copy(update={"tags": _track_tags(raw)})
        for track, raw in zip(release.tracks, medium.get("tracks") or (), strict=True)
    )
    known = {name: values for name, values in tags.items() if any(values)}
    return release.model_copy(update={"tags": known, "tracks": tracks})


def _read(data: dict[str, Any], medium: dict[str, Any], number: int = 1) -> Release:
    media = data.get("media") or []
    credits = data.get("artist-credit") or ()
    artist = _credit(credits)
    areas = [e.get("area") or {} for e in data.get("release-events") or ()]
    codes = [code for a in areas for code in a.get("iso-3166-1-codes") or ()]
    info = data.get("label-info") or ()
    return Release(
        id=data["id"],
        group=(data.get("release-group") or {}).get("id") or "",
        title=data["title"],
        artist=artist,
        sort_artist=_sort_credit(credits),
        various=any(
            (c.get("artist") or {}).get("id") == _VARIOUS_ARTISTS for c in credits
        ),
        kind=_kind(data.get("release-group")),
        date=data.get("date") or "",
        countries=_unique(a.get("name") for a in areas)
        or _unique([data.get("country")]),
        country_codes=_unique(codes) or _unique([data.get("country")]),
        labels=_unique((i.get("label") or {}).get("name") for i in info),
        catalog_numbers=_unique(i.get("catalog-number") for i in info),
        barcode=data.get("barcode") or "",
        packaging=data.get("packaging") or "",
        comment=data.get("disambiguation") or "",
        disc_number=medium.get("position") or number,
        disc_total=len(media),
        disc_title=medium.get("title") or "",
        tracks=tuple(
            ReleaseTrack(
                title=track["title"],
                artist=_credit(track.get("artist-credit")) or artist,
            )
            for track in medium.get("tracks") or ()
        ),
    )


def _read_found(data: dict[str, Any], track_count: int) -> list[Found]:
    """The discs of a release that fit, or the release itself if none does."""
    discs = [
        Found(
            **_read(data, medium, number).model_dump(),
            track_count=medium.get("track-count") or 0,
            fits=medium.get("track-count") == track_count,
            format=medium.get("format") or "",
        )
        for number, medium in enumerate(data.get("media") or (), start=1)
    ]
    return [disc for disc in discs if disc.fits] or discs[:1]


def _barcodes(barcode: str) -> list[str]:
    """The same number can be listed with or without the zeros at its start."""
    digits = re.sub(r"\D", "", barcode)
    short = digits.lstrip("0")
    return sorted({digits, short, short.zfill(12), short.zfill(13)}) if short else []


def _words(field: str, text: str, every: bool) -> str:
    """Nothing in what someone types can be a command to the search."""
    # In lowercase, "and", "or" and "not" are ordinary words, too.
    words = [
        re.sub(r'([-+&|!(){}\[\]^"~*?:\\/])', r"\\\1", word)
        for word in text.lower().split()
        if re.search(r"\w", word)
    ]
    joined = (" AND " if every else " OR ").join(words)
    return f"{field}:({joined})" if words else ""


class MusicBrainz:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._last = 0.0
        self._turn = asyncio.Lock()

    async def take_turn(self) -> None:
        """Wait until it's fine to ask MusicBrainz something.

        whipper asks it things too, so a rip holds the turn while it does.
        """
        await self._turn.acquire()
        try:
            await asyncio.sleep(
                max(self._last + _SECONDS_BETWEEN - time.monotonic(), 0)
            )
        except asyncio.CancelledError:
            self._turn.release()
            raise

    def end_turn(self) -> None:
        self._last = time.monotonic()
        self._turn.release()

    async def look_up(self, disc_id: str) -> list[Release]:
        """Every release that this disc could be."""
        answer = await self._ask(f"discid/{disc_id}", inc=_INCLUDE)
        try:
            found = answer.get("releases") or [] if answer is not None else []
            releases = [read_release(data, disc_id) for data in found]
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise LookupFailed("unexpected answer") from error
        return [release for release in releases if release]

    async def search(
        self, barcode: str, artist: str, album: str, track_count: int
    ) -> list[Found]:
        """Releases by barcode, or by name. The ones that fit the disc come first."""
        queries = []
        if numbers := _barcodes(barcode):
            queries.append(f"barcode:({' OR '.join(numbers)})")
        else:
            for every in (True, False):
                parts = _words("artist", artist, every), _words("release", album, every)
                queries.append(" AND ".join(part for part in parts if part))
        for query in dict.fromkeys(q for q in queries if q):
            answer = await self._ask("release", query=query, limit=str(_MOST_ASKED))
            try:
                found = [
                    disc
                    for data in (answer or {}).get("releases") or ()
                    for disc in _read_found(data, track_count)
                ]
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                raise LookupFailed("unexpected answer") from error
            if found:
                # Sorting keeps MusicBrainz's order, which has the best ones first.
                return sorted(found, key=lambda d: (not d.fits, "CD" not in d.format))
        return []

    async def others(self, group: str, track_count: int) -> list[Found]:
        """The CDs in a release group that have this many tracks."""
        if not _ID.fullmatch(group):
            return []
        params = {
            "release-group": group,
            "inc": _INCLUDE_OTHERS,
            "limit": str(_MOST_ASKED),
        }
        found: list[Found] = []
        seen = 0
        for _ in range(_MOST_PAGES):
            answer = await self._ask("release", **params) or {}
            try:
                page = answer.get("releases") or ()
                found += [
                    disc
                    for data in page
                    for disc in _read_found(data, track_count)
                    # Nobody has a download or a film in a CD drive.
                    if disc.fits and (not disc.format or "CD" in disc.format)
                ]
                seen += len(page)
                if not page or seen >= int(answer.get("release-count") or 0):
                    break
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                raise LookupFailed("unexpected answer") from error
            params["offset"] = str(seen)
        return found

    async def release(self, release_id: str, disc_number: int) -> Release | None:
        """One disc of a release, with everything that belongs in the tags."""
        if not _ID.fullmatch(release_id):
            return None
        include = _INCLUDE + _INCLUDE_PEOPLE
        data = await self._ask(f"release/{release_id}", inc=include)
        try:
            for number, medium in enumerate((data or {}).get("media") or (), start=1):
                if (medium.get("position") or number) == disc_number:
                    return _with_tags(_read(data, medium, number), data, medium)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise LookupFailed("unexpected answer") from error
        return None

    def attach_address(self, toc: Toc) -> str:
        return toc.attach_address

    async def _ask(self, path: str, **params: str) -> Any:
        """The answer, or None if MusicBrainz doesn't know this."""
        # A "+" separates what to include, so it must stay as it is.
        query = urlencode({**params, "fmt": "json"}, safe="+")
        for wait in (*_WAITS, None):
            await self.take_turn()
            try:
                reply = await self._client.get(f"{_ADDRESS}{path}?{query}")
            except httpx.HTTPError as error:
                raise LookupFailed(type(error).__name__) from error
            finally:
                self.end_turn()
            if reply.status_code == 404:
                return None
            if reply.status_code == 503 and wait is not None:
                await asyncio.sleep(wait)
                continue
            break
        if reply.status_code != 200:
            raise LookupFailed(f"status {reply.status_code}")
        try:
            answer = reply.json()
        except ValueError as error:
            raise LookupFailed("unexpected answer") from error
        if not isinstance(answer, dict):
            raise LookupFailed("unexpected answer")
        return _shortened(answer)
