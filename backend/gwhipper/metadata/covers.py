"""Small covers for the page, from the Cover Art Archive.

gwhipper fetches them, so that browsers never contact another site.
"""

import asyncio
import re
from collections import defaultdict
from pathlib import Path

import httpx

_ADDRESS = "https://coverartarchive.org/release/{}/front-250"
_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_JPEG = b"\xff\xd8\xff"
_MOST_BYTES = 2 * 1024 * 1024


class Covers:
    def __init__(self, client: httpx.AsyncClient, folder: Path) -> None:
        self._client = client
        self._folder = folder
        self._missing: set[str] = set()
        self._turns: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def get(self, release_id: str) -> bytes | None:
        if not _ID.fullmatch(release_id) or release_id in self._missing:
            return None
        saved = self._folder / f"{release_id}.jpg"
        async with self._turns[release_id]:
            if saved.exists():
                return await asyncio.to_thread(saved.read_bytes)
            try:
                image = await self._fetch(release_id)
            except httpx.HTTPError:
                return None  # Perhaps it works next time.
            if image is None:
                self._missing.add(release_id)
                return None
            await asyncio.to_thread(self._save, saved, image)
            return image

    def _save(self, path: Path, image: bytes) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(image)
        partial.replace(path)

    async def _fetch(self, release_id: str) -> bytes | None:
        address = _ADDRESS.format(release_id)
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
