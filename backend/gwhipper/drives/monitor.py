"""Keeps an up-to-date picture of every drive and tells listeners about changes."""

import asyncio
import logging
import re
from collections.abc import Callable

from gwhipper.drives.detector import Detector
from gwhipper.drives.model import (
    DetectedDrive,
    DriveSettings,
    DriveState,
    DriveView,
    identify,
)
from gwhipper.drives.store import DriveStore

log = logging.getLogger(__name__)


def _by_port(drive: DetectedDrive) -> list[tuple[int, str]]:
    """Sorts port 1-2 before 1-10."""
    parts = re.findall(r"\d+|\D+", drive.port)
    return [(int(p), "") if p.isdecimal() else (-1, p) for p in parts]


class DriveMonitor:
    def __init__(
        self, detector: Detector, store: DriveStore, interval: float = 2.0
    ) -> None:
        self._detector = detector
        self._store = store
        self._interval = interval
        self._changed = asyncio.Condition()
        self._refreshing = asyncio.Lock()
        self.drives: list[DriveView] = []
        self.version = 0
        # Called with every look at the drives, whether or not anything changed.
        self.on_look: Callable[[list[DriveView]], None] = lambda _: None

    async def run(self) -> None:
        while True:
            try:
                await self.refresh()
            except Exception:
                log.exception("Checking the drives failed. Trying again shortly.")
            await asyncio.sleep(self._interval)

    async def refresh(self) -> None:
        async with self._refreshing:
            drives = await asyncio.to_thread(self._look)
            changed = drives != self.drives or not self.version
            self.drives = drives
            self.on_look(drives)
            if changed:
                await self.announce()

    async def announce(self) -> None:
        """Tell everyone who is waiting that there is something new."""
        async with self._changed:
            self.version += 1
            self._changed.notify_all()

    async def wait_for_change(self, seen: int, timeout: float) -> bool:
        """Wait until there is something newer than `seen`, or time runs out."""
        try:
            async with asyncio.timeout(timeout), self._changed:
                await self._changed.wait_for(lambda: self.version != seen)
            return True
        except TimeoutError:
            return False

    def get(self, drive_id: str) -> DriveView | None:
        return next((d for d in self.drives if d.id == drive_id), None)

    def _look(self) -> list[DriveView]:
        """Saved drives first, in the order they were first saved, then the rest.

        A card's place must not depend on anything that changes by itself, so
        that people find each drive where they left it.
        """
        saved = self._store.all()
        connected = identify(self._detector.detect(), saved)
        views = []
        for drive in saved:
            now = connected.pop(drive.id, None)
            if now and now.port != drive.port:
                self._store.set_port(drive.id, now.port)
            source = now or drive
            views.append(
                DriveView(
                    id=drive.id,
                    device=now.device if now else None,
                    vendor=source.vendor,
                    model=source.model,
                    revision=source.revision,
                    serial=source.serial,
                    port=source.port,
                    state=now.state if now else DriveState.NOT_CONNECTED,
                    settings=drive.settings,
                    saved=True,
                    defeats_cache=drive.defeats_cache,
                )
            )
        for drive_id, new in sorted(connected.items(), key=lambda d: _by_port(d[1])):
            views.append(
                DriveView(
                    id=drive_id,
                    device=new.device,
                    vendor=new.vendor,
                    model=new.model,
                    revision=new.revision,
                    serial=new.serial,
                    port=new.port,
                    state=new.state,
                    settings=DriveSettings(),
                    saved=False,
                )
            )
        return views
