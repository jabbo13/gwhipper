"""Looks up discs on MusicBrainz, within its limits.

https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting
"""

import asyncio
import time
from collections.abc import Iterable
from typing import Any

import httpx

from gwhipper import __version__
from gwhipper.metadata.model import Release, ReleaseTrack

# MusicBrainz asks for a contact address here. Add the project's page once the
# repository is public.
USER_AGENT = f"gwhipper/{__version__}"
_ADDRESS = "https://musicbrainz.org/ws/2/discid/"
_VARIOUS_ARTISTS = "89ad4ac3-39f7-470e-963a-56509c546377"
_INCLUDE = "artist-credits+recordings+release-groups+labels"
_SECONDS_BETWEEN = 1.1
# Seconds to wait each time it says it is busy. About a minute in total.
_WAITS = (2, 4, 8, 16, 30)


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
    media = data.get("media") or []
    for medium in media:
        if any(disc.get("id") == disc_id for disc in medium.get("discs") or ()):
            break
    else:
        return None
    credits = data.get("artist-credit") or ()
    artist = _credit(credits)
    areas = [(e.get("area") or {}).get("name") for e in data.get("release-events", ())]
    info = data.get("label-info") or ()
    return Release(
        id=data["id"],
        title=data["title"],
        artist=artist,
        sort_artist=_sort_credit(credits),
        various=any(
            (c.get("artist") or {}).get("id") == _VARIOUS_ARTISTS for c in credits
        ),
        kind=_kind(data.get("release-group")),
        date=data.get("date") or "",
        countries=_unique(areas) or _unique([data.get("country")]),
        labels=_unique((i.get("label") or {}).get("name") for i in info),
        catalog_numbers=_unique(i.get("catalog-number") for i in info),
        barcode=data.get("barcode") or "",
        packaging=data.get("packaging") or "",
        comment=data.get("disambiguation") or "",
        disc_number=medium.get("position") or 1,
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
        for wait in (*_WAITS, None):
            await self.take_turn()
            try:
                reply = await self._client.get(
                    _ADDRESS + disc_id, params={"inc": _INCLUDE, "fmt": "json"}
                )
            except httpx.HTTPError as error:
                raise LookupFailed(type(error).__name__) from error
            finally:
                self.end_turn()
            if reply.status_code == 404:
                return []
            if reply.status_code == 503 and wait is not None:
                await asyncio.sleep(wait)
                continue
            break
        if reply.status_code != 200:
            raise LookupFailed(f"status {reply.status_code}")
        try:
            found = reply.json().get("releases") or []
            releases = [read_release(data, disc_id) for data in found]
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise LookupFailed("unexpected answer") from error
        return [release for release in releases if release]
