"""Keeps other devices from using up gwhipper's connections.

Every open connection counts as an open file, and those are limited. uvicorn only
closes one that is idle after a request, not one that never asks for anything.
"""

import asyncio
from collections import Counter
from typing import Any

import h11
from uvicorn.protocols.http.h11_impl import H11Protocol

from gwhipper.api.protection import who

_SECONDS_TO_ASK = 20.0  # for a whole request. The largest one is only 64 KB
_MOST_PER_ADDRESS = 100  # a browser uses about 6

_open: Counter[str] = Counter()


class LimitedConnection(H11Protocol):
    _address: str | None = None
    _deadline: asyncio.TimerHandle | None = None

    def connection_made(self, transport: Any) -> None:
        super().connection_made(transport)
        self._address = who(self.client[0]) if self.client else "unknown"
        _open[self._address] += 1
        if _open[self._address] > _MOST_PER_ADDRESS:
            transport.abort()
            return
        self._watch()

    def connection_lost(self, exc: Exception | None) -> None:
        self._stop_watching()
        if self._address is not None:
            _open[self._address] -= 1
            if not _open[self._address]:
                del _open[self._address]
            self._address = None
        super().connection_lost(exc)

    def data_received(self, data: bytes) -> None:
        super().data_received(data)
        self._watch()

    def _watch(self) -> None:
        """The time starts with the first part of a request, and more parts add none."""
        if self.conn.their_state not in (h11.IDLE, h11.SEND_BODY):
            self._stop_watching()
        elif self._deadline is None and not self.transport.is_closing():
            self._deadline = self.loop.call_later(_SECONDS_TO_ASK, self.transport.abort)

    def _stop_watching(self) -> None:
        if self._deadline is not None:
            self._deadline.cancel()
            self._deadline = None
