"""The addresses for the history of rips."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from gwhipper.api.views import History, HistoryDetails, HistoryRip
from gwhipper.rips.history import find
from gwhipper.rips.manager import Refused, RipManager
from gwhipper.rips.model import Reason, Rip, RipState


def _shown(rip: Rip, manager: RipManager) -> HistoryRip:
    shown = HistoryRip.of(rip, manager)
    shown.waiting = manager.is_waiting(rip)
    return shown


def _minutes(rip: Rip) -> int | None:
    # Nobody knows when gwhipper stopped, only when it was started again.
    if rip.ended_at is None or rip.reason is Reason.RESTARTED:
        return None
    return max(1, round((rip.ended_at - rip.started_at) / 60))


def add_addresses(private: APIRouter, manager: RipManager) -> None:
    def waiting_rips() -> set[int]:
        may_wait = {RipState.FAILED, RipState.INTERRUPTED, RipState.PENDING}
        ids = [entry.id for entry in manager.ended() if entry.state in may_wait]
        rips = [manager.rip(rip_id) for rip_id in ids]
        return {rip.id for rip in rips if rip and manager.is_waiting(rip)}

    @private.get("/history")
    def history(
        words: Annotated[str, Query(max_length=300)] = "",
        result: RipState | None = None,
        limit: Annotated[int, Query(ge=1, le=100_000)] = 50,
    ) -> History:
        everything = manager.ended()
        found = find(everything, words, result)
        rips = [manager.rip(entry.id) for entry in found[:limit]]
        waiting = len(waiting_rips())
        return History(
            # The window has the messages. The list doesn't need them.
            rips=[
                _shown(rip.model_copy(update={"messages": ()}), manager)
                for rip in rips
                if rip
            ],
            matching=len(found),
            removable=len(everything) - waiting,
            waiting=waiting,
        )

    @private.get("/history/{rip_id}")
    def details(rip_id: int) -> HistoryDetails:
        rip = manager.rip(rip_id)
        if not rip or rip.state is RipState.RIPPING:
            raise HTTPException(404, "not_in_history")
        return HistoryDetails(
            rip=_shown(rip, manager),
            minutes=_minutes(rip),
            folder=manager.folder(rip),
            has_tracks=manager.has_tracks(rip),
            no_cover=rip.no_cover,
            log=manager.log(rip_id),
        )

    @private.delete("/history", status_code=204)
    async def clear() -> None:
        entries = await asyncio.to_thread(manager.ended)
        await manager.remove([entry.id for entry in entries])

    @private.delete("/history/{rip_id}", status_code=204)
    async def remove(rip_id: int) -> None:
        if not await manager.remove([rip_id]):
            raise Refused("already_done")
