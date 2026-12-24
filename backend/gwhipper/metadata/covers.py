"""Covers for the page and for files, from the Cover Art Archive.

A release without one can borrow the one of its release group: all releases of the
album. gwhipper fetches them, so that browsers never contact another site.
"""

import asyncio
import re
import threading
from contextlib import suppress
from pathlib import Path

import httpx

_ADDRESS = "https://coverartarchive.org/{}/{}/front-{}"
_RELEASE, _GROUP = "release", "release-group"
_FOR_PAGE, _FOR_FILES = 250, 500  # pixels. whipper uses the same size for files
_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_JPEG = b"\xff\xd8\xff"
_MOST_BYTES = 2 * 1024 * 1024
_MOST_SAVED = 200 * 1024 * 1024  # room for thousands of albums
_MOST_MISSING = 10_000
_AT_ONCE = 8


class Covers:
    def __init__(self, client: httpx.AsyncClient, folder: Path) -> None:
        self._client = client
        self._folder = folder
        self._missing: set[str] = set()
        self._saving = threading.Lock()
        # The same cover always gets the same turn, so it's only fetched once.
        self._turns = [asyncio.Lock() for _ in range(_AT_ONCE)]

    async def get(self, release_id: str) -> bytes | None:
        return await self._get(_RELEASE, release_id)

    async def borrowed(self, release_id: str, group: str) -> bytes | None:
        """The release group's cover, if it's certain that the release has none."""
        await self.get(release_id)
        return await self._get(_GROUP, group) if release_id in self._missing else None

    async def _get(self, kind: str, mbid: str) -> bytes | None:
        if not _ID.fullmatch(mbid) or mbid in self._missing:
            return None
        saved = self._folder / f"{mbid}.jpg"
        async with self._turns[hash(mbid) % _AT_ONCE]:
            with suppress(FileNotFoundError):
                return await asyncio.to_thread(saved.read_bytes)
            try:
                image = await self._fetch(kind, mbid, _FOR_PAGE)
            except httpx.HTTPError:
                return None  # Perhaps it works next time.
            if image is None:
                if len(self._missing) >= _MOST_MISSING:
                    self._missing.clear()
                self._missing.add(mbid)
                return None
            await asyncio.to_thread(self._save, saved, image)
            return image

    async def for_files(self, release_id: str, group: str) -> bytes | None:
        """The cover that goes with an album's files."""
        try:
            for kind, mbid in ((_RELEASE, release_id), (_GROUP, group)):
                if _ID.fullmatch(mbid):
                    image = await self._fetch(kind, mbid, _FOR_FILES)
                    if image:
                        return image
        except httpx.HTTPError:
            pass  # Better none than one that may be wrong.
        return None

    def _save(self, path: Path, image: bytes) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(image)
        partial.replace(path)
        self._make_room(path)

    def _make_room(self, newest: Path) -> None:
        """Delete the oldest covers. gwhipper fetches them again if it needs them."""
        with self._saving:
            saved = [(p.stat(), p) for p in self._folder.glob("*.jpg")]
            size = sum(status.st_size for status, _ in saved)
            for status, path in sorted(saved, key=lambda s: s[0].st_mtime):
                if size <= _MOST_SAVED:
                    return
                if path != newest:
                    path.unlink(missing_ok=True)
                    size -= status.st_size

    async def _fetch(self, kind: str, mbid: str, size: int) -> bytes | None:
        address = _ADDRESS.format(kind, mbid, size)
        async with self._client.stream("GET", address, follow_redirects=True) as reply:
            if reply.status_code >= 500:
                raise httpx.HTTPError("The archive is busy")
            if reply.status_code != 200:
                return None
            image = b""
            async for part in reply.aiter_bytes():
                image += part
                if len(image) > _MOST_BYTES:
                    return None
        return image if image.startswith(_JPEG) else None
