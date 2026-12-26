"""Knows what is in each drive, and runs the rips."""

import asyncio
import logging
import math
import time
from collections.abc import (
    Awaitable,
    Callable,
    Collection,
    Coroutine,
    Iterable,
    Mapping,
)
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from gwhipper.database import Database
from gwhipper.discs.toc import Toc
from gwhipper.drives.detector import Detector
from gwhipper.drives.model import DriveState, DriveView
from gwhipper.drives.monitor import DriveMonitor
from gwhipper.drives.store import DriveStore
from gwhipper.library.index import LibraryIndex, read_library
from gwhipper.library.names import Names, folder_name, name_rip, name_unknown
from gwhipper.metadata.model import Details, Found, Release
from gwhipper.metadata.musicbrainz import LookupFailed
from gwhipper.notify import AlertKind, Alerts
from gwhipper.rips.choosing import (
    Choice,
    ChosenBy,
    Doubt,
    Preference,
    choose,
    same_barcode,
)
from gwhipper.rips.finishing import add_cover, has_cover, name_files, shown_track
from gwhipper.rips.folders import Folders
from gwhipper.rips.history import Entry
from gwhipper.rips.model import (
    DONE,
    UNDECIDED,
    Reason,
    Rip,
    RipState,
    Track,
    TrackState,
)
from gwhipper.rips.store import RipStore
from gwhipper.settings import (
    CoverArt,
    Eject,
    NamingSettings,
    RipOptions,
    RipSettings,
    load,
)
from gwhipper.whipper.analysis import analyze
from gwhipper.whipper.command import Analyzed, Order, arguments, write_settings
from gwhipper.whipper.log import log_text, read_log
from gwhipper.whipper.output import Progress
from gwhipper.whipper.process import run_whipper

log = logging.getLogger(__name__)

_EMPTY = {
    DriveState.NO_DISC,
    DriveState.TRAY_OPEN,
    DriveState.NOT_AUDIO,
    DriveState.NOT_CONNECTED,
}
_DONE = {TrackState.RIPPED, TrackState.FAILED}
_MISSING = {TrackState.WAITING, TrackState.FAILED}
# How much must be read before the time left can be estimated.
_ENOUGH_TO_ESTIMATE = 0.02
# whipper is certainly done with MusicBrainz by then.
_LONGEST_TURN = 60.0
# A disc is in, whether or not it can be ripped.
_HOLDING = (DriveState.DISC_READY, DriveState.NOT_AUDIO)
_KEPT_MESSAGES = 60  # of each rip, once it has ended
_SECONDS_TO_CANCEL = 20.0
# A drive that can't find a barcode may search for a while.
_BARCODE_PATIENCE = 10.0
# So many looks at an empty drive in a row mean that someone took the disc out.
_LOOKS_EMPTY = 2
# How long the names of the library's folders are remembered.
_LIBRARY_SECONDS = 600.0
# Only say that the library is being checked if it takes this long.
_LIBRARY_PATIENCE = 0.5
# Analyzing a drive takes a few minutes. After this, it isn't going to end.
_LONGEST_ANALYSIS = 900.0
# How long a CD for analyzing a drive may take to find, before it counts as any other.
_SETTING_UP_SECONDS = 900.0
# whipper's own names for files, until gwhipper names them.
_UNNAMED = "%t. %n"


class Refused(Exception):
    """Something can't be done now. The reason is a word that the page explains."""

    def __init__(self, reason: str, folder: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.folder = folder  # in the library, if that's what it is about


class Lookup(StrEnum):
    LOOKING = "looking"
    FOUND = "found"
    NONE = "none"
    OFFLINE = "offline"  # MusicBrainz couldn't be reached
    UNREADABLE = "unreadable"  # the drive can't read the table of contents


class Disc(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    track_seconds: tuple[int, ...]
    lookup: Lookup
    attach_address: str = ""  # MusicBrainz's page for adding its disc ID
    releases: tuple[Release, ...] = ()
    is_cdr: bool = False  # known once whipper has refused it
    # What was found or typed for it, if whipper then refused it.
    wanted: Release | None = None
    already_have: dict[str, str] = {}  # release ID: folder in the library
    checking_library: bool = False
    barcode: str = ""  # stored on the disc
    same_barcode: tuple[str, ...] = ()  # the IDs of releases that have it, too
    suggested: str | None = None  # the ID of the release to rip, if that is clear
    doubt: Doubt | None = None  # why someone should check the only match
    # The album's other releases that fit. None means that they aren't listed yet.
    others: tuple[Found, ...] | None = None


class MusicBrainzLike(Protocol):
    async def look_up(self, disc_id: str) -> list[Release]: ...
    async def search(
        self, barcode: str, artist: str, album: str, track_count: int
    ) -> list[Found]: ...
    async def others(self, group: str, track_count: int) -> list[Found]: ...
    async def release(self, release_id: str, disc_number: int) -> Release | None: ...
    def attach_address(self, toc: Toc) -> str: ...
    async def take_turn(self) -> None: ...
    def end_turn(self) -> None: ...


@dataclass(frozen=True)
class Whipper:
    """How to start whipper, and what else to tell it about a drive's disc."""

    command: tuple[str, ...]
    tell: Callable[[str], Mapping[str, str]] = lambda _: {}


@dataclass(frozen=True)
class Album:
    """What a rip is called, wherever its names come from."""

    release_id: str | None
    title: str
    artist: str
    tracks: tuple[Track, ...]
    names: Names
    group: str = ""  # the ID of the release group
    release: Release | None = None  # only if gwhipper names the files itself
    chosen_by: ChosenBy | None = None  # for automatic rips
    country: str = ""


def _shown_title(release: Release) -> str:
    if release.disc_total < 2:
        return release.title
    return f"{release.title} (Disc {release.disc_number} of {release.disc_total})"


def _album(
    disc: Disc, release: Release, settings: NamingSettings, matched: bool
) -> Album:
    """Matched means that whipper finds this release for the disc, too."""
    tracks = []
    for number, seconds in enumerate(disc.track_seconds, start=1):
        track = shown_track(release, number)
        tracks.append(
            Track(
                number=number, title=track.title, artist=track.artist, seconds=seconds
            )
        )
    return Album(
        release.id or None,
        _shown_title(release),
        release.artist,
        tuple(tracks),
        name_rip(release, disc.id, settings),
        release.group,
        None if matched else release,
    )


def _has_names(rip: Rip) -> bool:
    """Can it go to the library?"""
    return rip.album.has_every_name if rip.album else rip.release_id is not None


def _with_details(rip: Rip, details: Details, settings: NamingSettings) -> Rip:
    release = details.as_release(len(rip.tracks))
    tracks = []
    for track in rip.tracks:
        shown = shown_track(release, track.number)
        named = {"title": shown.title, "artist": shown.artist}
        tracks.append(track.model_copy(update=named))
    changes = {
        "album": release,
        "title": _shown_title(release),
        "artist": release.artist,
        "tracks": tuple(tracks),
        "names": name_rip(release, rip.disc_id, settings),
    }
    return rip.model_copy(update=changes)


def _names(rip: Rip) -> Names:
    """What a rip should be called. The oldest ones were saved without it."""
    if rip.names:
        return rip.names
    if rip.release_id is None:
        return name_unknown(rip.disc_id)
    folder = rip.folder or folder_name(f"{rip.artist} - {rip.title}", windows=True)
    return Names(folder=folder, files="%t. %n")


class AnalysisState(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELED = "canceled"


class Analysis(BaseModel):
    """whipper's look at how a drive handles its audio cache."""

    model_config = ConfigDict(frozen=True)

    number: int  # tells one from the next
    state: AnalysisState


class Stopping(StrEnum):
    CANCELED = "canceled"
    UNPLUGGED = "unplugged"


class Slot:
    """What gwhipper knows about one drive's disc and rip."""

    def __init__(self) -> None:
        self.has_disc: bool | None = None  # None until the first look
        self.looks_empty = 0  # in a row
        self.not_audio: bool | None = None  # the same, for a disc without music
        self.disc: Disc | None = None
        self.rip: Rip | None = None  # the one on the drive's card
        self.identifying: asyncio.Task[None] | None = None
        self.ripping: asyncio.Task[None] | None = None
        self.working: asyncio.Task[int] | None = None  # whipper itself
        self.starting = False
        self.ejecting = False  # because someone asked
        self.analyzing: asyncio.Task[None] | None = None
        self.analysis: Analysis | None = None  # the last one
        # Until then, a disc that is put in is for analyzing the drive.
        self.setting_up_until = 0.0
        self.stopping: Stopping | None = None
        self.device: str | None = None  # that is being ripped from
        self.progress = Progress()
        self.minutes_left: int | None = None
        self.tracks_began: float | None = None
        self.shown: tuple[int | None, int | None, int] | None = None

    @property
    def busy(self) -> bool:
        return self.starting or self.ripping is not None or self.analyzing is not None


def _drive_name(drive: DriveView) -> str:
    return drive.settings.name or f"{drive.vendor} {drive.model}".strip()


def _album_words(rip: Rip) -> str:
    return f"{rip.title} by {rip.artist}" if rip.artist else rip.title


def _with_barcode(releases: Iterable[Release], barcode: str) -> tuple[str, ...]:
    """The IDs of the releases that have it."""
    same = same_barcode(tuple(releases), barcode)
    return tuple(dict.fromkeys(r.id for r in same))


async def _known(barcode: str) -> str:
    return barcode


async def _ignoring_answer(lookup: Coroutine[Any, Any, Choice]) -> None:
    await lookup


def _tracks_words(numbers: list[int]) -> str:
    if len(numbers) == 1:
        return f"Track {numbers[0]}"
    return f"Tracks {', '.join(map(str, numbers[:-1]))} and {numbers[-1]}"


def outcome_words(tracks: Iterable[Track]) -> str:
    """How a finished rip compares with AccurateRip, for an alert."""
    states = [track.state for track in tracks]
    count = len(states)
    accurate = states.count(TrackState.ACCURATE)
    differ = states.count(TrackState.NO_MATCH)
    if accurate == count:
        return f"All {count} tracks are accurate."
    if differ:
        return f"{differ} of {count} tracks don't match AccurateRip."
    if accurate:
        return f"{accurate} of {count} tracks are accurate. The rest aren't listed."
    return "This disc isn't in the AccurateRip database."


class RipManager:
    def __init__(
        self,
        database: Database,
        monitor: DriveMonitor,
        detector: Detector,
        folders: Folders,
        musicbrainz: MusicBrainzLike,
        whipper: Whipper,
        alerts: Alerts,
        find_cover: Callable[[str, str], Awaitable[bytes | None]],
    ) -> None:
        self._find_cover = find_cover
        self._database = database
        self._monitor = monitor
        self._detector = detector
        self._folders = folders
        self._musicbrainz = musicbrainz
        self._whipper = whipper
        self._alerts = alerts
        self._store = RipStore(database)
        self._drives = DriveStore(database)
        self._slots: dict[str, Slot] = {}
        self._background: set[asyncio.Task[None]] = set()
        self.undecided: list[Rip] = []  # the "Failed rips" page, newest first
        self.pending: list[Rip] = []  # the "Pending" page, newest first
        self._completing: set[int] = set()
        self._with_files: set[int] = set()
        self._library: LibraryIndex | None = None
        self._library_read_at = 0.0
        self._reading: asyncio.Task[LibraryIndex | None] | None = None
        monitor.on_look = self._drives_seen

    # --- Starting and stopping gwhipper

    async def recover(self) -> None:
        """Rips that were running when gwhipper stopped are now interrupted."""
        await asyncio.to_thread(self._folders.adopt_unknown)
        for rip in self._store.in_states({RipState.RIPPING}):
            await self._set_aside(rip, RipState.INTERRUPTED, Reason.RESTARTED)
            self._tell_problem(rip, Reason.RESTARTED)
        for rip in self._store.on_cards():
            self._slot(rip.drive_id).rip = rip
        for rip_id in await asyncio.to_thread(self._folders.leftovers):
            known = self._store.get(rip_id)
            unmoved = known and known.state in UNDECIDED and not known.folder
            if known and known.state is not RipState.RIPPING and not unmoved:
                await asyncio.to_thread(self._folders.clean_up, rip_id)
        await self._reload()
        self._later(self._warm_up())

    async def close(self) -> None:
        """Stop every rip. The next start marks them as interrupted."""
        tasks = [
            task
            for slot in self._slots.values()
            for task in (slot.identifying, slot.ripping, slot.analyzing)
            if task
        ]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # --- What the page shows

    def slot(self, drive_id: str) -> Slot | None:
        return self._slots.get(drive_id)

    def drive_with(self, disc_id: str) -> str | None:
        """The drive that holds this disc and could rip it now."""
        for drive_id, slot in self._slots.items():
            if slot.disc and slot.disc.id == disc_id and not slot.busy:
                return drive_id
        return None

    def has_files(self, rip: Rip) -> bool:
        return rip.state is RipState.PENDING or rip.id in self._with_files

    def output(self, rip_id: int) -> tuple[list[str], str] | None:
        """What whipper has printed so far, and the line that it is rewriting now."""
        for slot in self._slots.values():
            if slot.rip and slot.rip.id == rip_id and slot.progress.messages:
                ripping = slot.rip.state is RipState.RIPPING
                return list(
                    slot.progress.messages
                ), slot.progress.now if ripping else ""
        rip = self._store.get(rip_id)
        return (list(rip.messages), "") if rip else None

    async def track_file(self, rip_id: int, number: int) -> Path | None:
        """A track to listen to."""
        rip = self._store.get(rip_id)
        return await asyncio.to_thread(self._track, rip, number) if rip else None

    def _track(self, rip: Rip, number: int) -> Path | None:
        place = self._place(rip)
        if not place:
            return None
        name = next((t.file for t in rip.tracks if t.number == number), None)
        try:
            return self._folders.track(rip.id, rip.folder, place, number, name)
        except (OSError, ValueError) as error:
            log.warning("Track %d can't be played: %s", number, error)
            return None

    def _place(self, rip: Rip) -> Path | None:
        """The folder that a rip's own folder is in, if it has one."""
        if rip.state in UNDECIDED:
            return self._folders.failed
        return {
            RipState.FINISHED: self._folders.library,
            RipState.KEPT: self._folders.library,
            RipState.PENDING: self._folders.pending,
        }.get(rip.state)

    # --- The history

    def ended(self) -> list[Entry]:
        return self._store.ended()

    def rip(self, rip_id: int) -> Rip | None:
        return self._store.get(rip_id)

    def log(self, rip_id: int) -> str | None:
        return self._store.log(rip_id)

    def is_waiting(self, rip: Rip) -> bool:
        """Does it still need someone, on the Failed rips or Pending page?"""
        if rip.state is RipState.PENDING:
            # People may have moved its folder themselves. Then nothing can be done.
            moving = rip.id in self._completing
            return moving or self._folders.is_pending(rip.folder or "")
        return rip.state in UNDECIDED

    def folder(self, rip: Rip) -> str | None:
        """Where gwhipper put it."""
        place = self._place(rip)
        return (place / rip.folder).as_posix() if place and rip.folder else None

    def has_tracks(self, rip: Rip) -> bool:
        """Is there still something to listen to?"""
        return any(self._track(rip, track.number) for track in rip.tracks)

    async def remove(self, rip_ids: Collection[int]) -> int:
        """Take rips out of the history. Returns how many. Their files stay."""
        for slot in self._slots.values():
            # It may still be opening the tray.
            ended = slot.rip and slot.rip.state is not RipState.RIPPING
            if slot.ripping and ended and slot.rip and slot.rip.id in rip_ids:
                await asyncio.wait({slot.ripping}, timeout=_SECONDS_TO_CANCEL)
        busy = {s.rip.id for s in self._slots.values() if s.rip and s.busy}
        gone = set()
        for rip_id in rip_ids:
            rip = self._store.get(rip_id)
            if not rip or rip.state is RipState.RIPPING or self.is_waiting(rip):
                continue
            if rip_id not in busy:
                gone.add(rip_id)
        for slot in self._slots.values():
            if slot.rip and slot.rip.id in gone:
                slot.rip = None
        self._store.remove(gone)
        await self._check_library_again()
        await self._monitor.announce()
        return len(gone)

    async def _reload(self) -> None:
        self.undecided = self._store.in_states(UNDECIDED)
        pending = self._store.in_states({RipState.PENDING})

        def still_there() -> list[Rip]:
            return [r for r in pending if self._folders.is_pending(r.folder or "")]

        self.pending = await asyncio.to_thread(still_there)
        with_files = set()
        for rip in self.undecided:
            unmoved = await asyncio.to_thread(self._folders.has_work, rip.id)
            if rip.folder or unmoved:
                with_files.add(rip.id)
        self._with_files = with_files
        await self._monitor.announce()

    def _announce(self) -> None:
        self._later(self._monitor.announce())

    def _later(self, action: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(action)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    # --- Discs

    def _slot(self, drive_id: str) -> Slot:
        return self._slots.setdefault(drive_id, Slot())

    def _drives_seen(self, drives: list[DriveView]) -> None:
        for drive in drives:
            slot = self._slot(drive.id)
            if slot.analyzing:
                if drive.device != slot.device:
                    slot.analyzing.cancel()
            elif slot.working:
                if drive.device != slot.device and not slot.stopping:
                    # whipper would keep trying to read a drive that is gone.
                    slot.stopping = Stopping.UNPLUGGED
                    slot.working.cancel()
            elif slot.busy:
                continue
            elif drive.state is DriveState.DISC_READY:
                slot.not_audio = False
                if not slot.has_disc:
                    new = slot.has_disc is False
                    # Not a drive that lost sight of its disc, or was plugged in again.
                    put_in = new and slot.looks_empty >= _LOOKS_EMPTY
                    slot.has_disc = True
                    slot.identifying = asyncio.create_task(
                        self._identify(slot, drive, new, put_in)
                    )
                slot.looks_empty = 0
            elif drive.state in _EMPTY:
                slot.has_disc = False
                if drive.state is DriveState.TRAY_OPEN:
                    slot.looks_empty = _LOOKS_EMPTY
                elif drive.state is DriveState.NO_DISC:
                    slot.looks_empty += 1
                else:
                    slot.looks_empty = 0
                self._forget_disc(slot)
                not_audio = drive.state is DriveState.NOT_AUDIO
                if not_audio and slot.not_audio is False:
                    self._tell_disc_problem(
                        drive,
                        "Not an audio CD",
                        "Swap it for an audio CD.",
                        AlertKind.NOT_AUDIO,
                    )
                slot.not_audio = not_audio
                if drive.state is DriveState.NOT_AUDIO and slot.rip:
                    self._leave_card(slot)
        for drive_id in self._slots.keys() - {drive.id for drive in drives}:
            if not self._slots[drive_id].busy:
                self._forget_disc(self._slots.pop(drive_id))

    def _forget_disc(self, slot: Slot) -> None:
        slot.disc = None
        if slot.identifying:
            slot.identifying.cancel()
            slot.identifying = None

    def _leave_card(self, slot: Slot) -> None:
        """Another disc is in the drive, so its card moves on."""
        if slot.rip:
            self._store.save(slot.rip.model_copy(update={"on_card": False}))
            slot.rip = None

    async def _identify(
        self, slot: Slot, drive: DriveView, new: bool, put_in: bool
    ) -> None:
        assert drive.device  # noqa: S101 - a drive with a disc has one
        try:
            toc: Toc = await asyncio.to_thread(self._detector.read_toc, drive.device)
        except OSError as error:
            log.warning("%s can't read its disc: %s", drive.device, error)
            self._leave_card(slot)
            slot.disc = Disc(id="", track_seconds=(), lookup=Lookup.UNREADABLE)
            await self._monitor.announce()
            if new:
                self._tell_disc_problem(
                    drive, "Can't read disc", "Clean it, or try another drive."
                )
            return
        disc = Disc(
            id=toc.disc_id,
            track_seconds=toc.track_seconds,
            lookup=Lookup.LOOKING,
            attach_address=self._musicbrainz.attach_address(toc),
        )
        rip = slot.rip
        if rip and (rip.disc_id != disc.id or (new and rip.state in DONE)):
            self._leave_card(slot)
        settings = load(self._database, RipSettings)
        setting_up = time.monotonic() < slot.setting_up_until
        automatic = settings.automatic and put_in and not setting_up
        failed = self._failed_before(disc.id) if automatic else None
        preference = Preference(settings.country, settings.other_country)
        choice = await self._look_up(
            slot,
            disc,
            drive if new and not slot.rip and not failed else None,
            drive.device,
            preference if automatic else None,
            check_others=not failed,
        )
        if automatic:
            await self._rip_automatically(slot, drive, choice, failed)

    def _failed_before(self, disc_id: str) -> Rip | None:
        """The last rip of this disc that waits for a decision."""
        rips = self._store.in_states(UNDECIDED)
        return next((rip for rip in rips if rip.disc_id == disc_id), None)

    async def _rip_automatically(
        self, slot: Slot, drive: DriveView, choice: Choice, failed: Rip | None
    ) -> None:
        disc = slot.disc
        if not disc or (not failed and not choice.release):
            return  # someone has already been told what is needed
        if failed and not failed.album and disc.lookup is Lookup.OFFLINE:
            self._tell_offline(drive)  # whipper needs MusicBrainz for this one
            return
        # Reading the barcode may have kept the drive from saying what is in it.
        await self._monitor.refresh()
        try:
            if failed:
                await self._again(drive.id, disc, failed, None)
            elif choice.release:
                await self.start(drive.id, choice.release.id, chosen_by=choice.by)
        except Refused as refused:
            # Someone was faster, took the disc out, or was already told.
            if refused.reason in ("already_ripping", "no_disc", "already_have"):
                return
            advice = "Its card says what is wrong when you choose “Rip”."
            if refused.reason == "needs_setup":
                advice = "Set up the drive first."
            elif refused.reason.startswith("folder_"):
                advice = "Check the folders in Settings, then choose “Rip”."
            self._tell_disc_problem(drive, "Can't rip automatically", advice)

    async def _read_barcode(self, device: str) -> str:
        try:
            async with asyncio.timeout(_BARCODE_PATIENCE):
                return await asyncio.to_thread(self._detector.read_barcode, device)
        except (OSError, TimeoutError) as error:
            # Many discs have none, and some drives can't read it.
            log.info("%s gave no barcode: %s", device, error or "it took too long")
            return ""

    async def _look_up(
        self,
        slot: Slot,
        disc: Disc,
        tell: DriveView | None,
        device: str | None = None,
        preference: Preference | None = None,
        check_others: bool = True,
    ) -> Choice:
        """With a device, the barcode is read from its disc, too.

        Unless gwhipper may pick a release, the only match isn't trusted if the album
        has other releases that fit.
        """
        pick = load(self._database, RipSettings).pick_release
        slot.disc = disc.model_copy(update={"lookup": Lookup.LOOKING})
        await self._monitor.announce()
        releases: list[Release] = []
        barcode = asyncio.create_task(
            self._read_barcode(device) if device else _known(disc.barcode)
        )
        try:
            releases = await self._musicbrainz.look_up(disc.id)
            lookup = Lookup.FOUND if releases else Lookup.NONE
        except LookupFailed as error:
            log.warning("MusicBrainz couldn't be reached: %s", error)
            lookup = Lookup.OFFLINE
        except asyncio.CancelledError:
            barcode.cancel()
            raise
        stored = await barcode
        choice = Choice()
        if releases:
            choice = choose(releases, stored, preference, pick=pick)
        others = None
        if check_others and not pick and choice.release:
            try:
                others = await self._others(disc, choice.release, releases)
            except LookupFailed as error:
                log.warning("MusicBrainz couldn't list other releases: %s", error)
            if others or others is None:
                choice = Choice(doubt=Doubt.OTHERS)
        found = {
            "lookup": lookup,
            "releases": tuple(releases),
            "barcode": stored,
            "same_barcode": _with_barcode((*releases, *(others or ())), stored),
            "others": others,
            "suggested": choice.release.id if choice.release else None,
            "doubt": choice.doubt,
        }
        disc = disc.model_copy(update=found)
        checking = asyncio.create_task(self._already_have(disc.id, releases))
        try:
            await asyncio.wait({checking}, timeout=_LIBRARY_PATIENCE)
            if not checking.done():
                slot.disc = disc.model_copy(update={"checking_library": True})
                await self._monitor.announce()
            self._tell_lookup(disc, tell)
            have = await checking
        finally:
            checking.cancel()
        # It may have turned out to be a CD-R in the meantime.
        is_cdr = slot.disc.is_cdr if slot.disc else False
        more = {"already_have": have, "is_cdr": is_cdr}
        slot.disc = disc.model_copy(update=more)
        await self._monitor.announce()
        only = choice.release
        if tell and only and only.id in have and not slot.busy:
            album = f"{only.title} by {only.artist}"
            self._alerts.tell(
                AlertKind.ALREADY_HAVE,
                "You may already have this",
                f"{album} in {_drive_name(tell)}. Your library has "
                f"{have[only.id]}. Swap the disc, or choose “Rip anyway”.",
            )
        return choice

    async def _others(
        self, disc: Disc, release: Release, matching: Iterable[Release]
    ) -> tuple[Found, ...]:
        """The other releases of its album that the disc could be."""
        count = len(disc.track_seconds)
        found = await self._musicbrainz.others(release.group, count)
        known = {(r.id, r.disc_number) for r in matching}
        others = [r for r in found if (r.id, r.disc_number) not in known]
        return await self._with_folders(disc.id, others)

    async def _with_folders(
        self, disc_id: str, others: Iterable[Found]
    ) -> tuple[Found, ...]:
        """One by one, because two of them can be CDs of the same release."""
        result = []
        for other in others:
            have = await self._already_have(disc_id, [other])
            result.append(other.model_copy(update={"folder": have.get(other.id)}))
        return tuple(result)

    async def list_others(self, drive_id: str) -> None:
        """Someone wants to choose another release than the one that was found."""
        slot = self._slots.get(drive_id)
        if slot and slot.identifying:
            await asyncio.wait({slot.identifying})
        disc = slot.disc if slot else None
        if not slot or not disc or disc.lookup is not Lookup.FOUND:
            raise Refused("no_disc")
        likely = [r for r in disc.releases if disc.doubt or r.id == disc.suggested]
        if disc.others is not None or not likely:
            return
        try:
            others = await self._others(disc, likely[0], disc.releases)
        except LookupFailed as error:
            log.warning("MusicBrainz couldn't list other releases: %s", error)
            raise Refused("musicbrainz_unreachable") from error
        now = slot.disc
        if not now or now.id != disc.id or now.releases != disc.releases:
            raise Refused("no_disc")
        update: dict[str, Any] = {
            "others": others,
            "same_barcode": _with_barcode((*now.releases, *others), now.barcode),
        }
        if now.doubt is Doubt.OTHERS and not others:
            # They couldn't be listed when the disc was put in. Now it's clear.
            update |= {"doubt": None, "suggested": likely[0].id}
        slot.disc = now.model_copy(update=update)
        await self._monitor.announce()

    def _tell_lookup(self, disc: Disc, tell: DriveView | None) -> None:
        releases, lookup = disc.releases, disc.lookup
        if tell and disc.doubt:
            why = {
                Doubt.BARCODE: "The only release that matches has a different barcode "
                "than the disc.",
                Doubt.COUNTRY: "The only release that matches isn't from your "
                "preferred country.",
                Doubt.OTHERS: "The album has other releases, so you may have "
                "another one."
                if disc.others
                else "gwhipper couldn't check for other releases of the album.",
            }[disc.doubt]
            self._alerts.tell(
                AlertKind.SEVERAL_MATCH,
                "Check the release",
                f"{releases[0].title} by {releases[0].artist} in {_drive_name(tell)}. "
                f"{why} The rip waits for you.",
            )
        elif tell and len(releases) > 1 and not disc.suggested:
            self._alerts.tell(
                AlertKind.SEVERAL_MATCH,
                "Which release?",
                f"{len(releases)} releases match the disc in {_drive_name(tell)}: "
                f"{releases[0].title}. Choose one to start the rip.",
            )
        elif tell and lookup is Lookup.NONE:
            self._alerts.tell(
                AlertKind.NONE_MATCH,
                "No release matches",
                f"MusicBrainz doesn't know the disc in {_drive_name(tell)}. "
                "Find its release, or enter its details, to start the rip.",
            )
        elif tell and lookup is Lookup.OFFLINE:
            self._tell_offline(tell)

    def _tell_offline(self, drive: DriveView) -> None:
        self._tell_disc_problem(
            drive,
            "Can't look up disc",
            "MusicBrainz can't be reached. Look it up again, or enter its "
            "details yourself.",
        )

    # --- The music library

    async def _warm_up(self) -> None:
        await self._start_reading()

    async def _start_reading(self) -> LibraryIndex | None:
        """The names of the library's folders. Read once for everyone who asks."""
        age = time.monotonic() - self._library_read_at
        if self._library and age < _LIBRARY_SECONDS:
            return self._library
        if not self._reading:
            self._reading = asyncio.create_task(self._read_library())
        return await asyncio.shield(self._reading)

    async def _read_library(self) -> LibraryIndex | None:
        try:
            self._library = await asyncio.to_thread(read_library, self._folders.library)
            self._library_read_at = time.monotonic()
        except FileNotFoundError:
            self._library = None  # gwhipper makes it when it's first needed
        except OSError as error:
            log.warning("The music library can't be read: %s", error)
            self._library = None
        finally:
            self._reading = None
        return self._library

    async def _already_have(
        self, disc_id: str, releases: Iterable[Release]
    ) -> dict[str, str]:
        """The folder that may already hold each release."""
        releases = list(releases)
        if not releases:
            return {}
        for folder in self._store.folders_of(disc_id):
            if await asyncio.to_thread(self._folders.in_library, folder):
                return dict.fromkeys((r.id for r in releases), folder)
        library = await self._start_reading()
        if not library:
            return {}

        def find() -> dict[str, str]:
            found = {r.id: library.find(r) for r in releases}
            return {release: folder for release, folder in found.items() if folder}

        try:
            return await asyncio.to_thread(find)
        except OSError as error:  # its disk may have just gone away
            log.warning("The music library can't be read: %s", error)
            return {}

    async def _check_library_again(self) -> None:
        """After a rip, which may be what the disc in a drive would be compared to."""
        for slot in self._slots.values():
            disc = slot.disc
            if disc and disc.lookup is Lookup.FOUND and not disc.checking_library:
                have = await self._already_have(disc.id, disc.releases)
                others = disc.others and await self._with_folders(disc.id, disc.others)
                if slot.disc is disc:
                    slot.disc = disc.model_copy(
                        update={"already_have": have, "others": others}
                    )

    def _tell_disc_problem(
        self,
        drive: DriveView,
        title: str,
        advice: str,
        kind: AlertKind = AlertKind.DISC_PROBLEM,
    ) -> None:
        """The disc waits for someone, who may not be watching the page."""
        self._alerts.tell(kind, title, f"The disc in {_drive_name(drive)}. {advice}")

    async def look_up_again(self, drive_id: str) -> Lookup:
        """Ask MusicBrainz once more, and wait for its answer."""
        slot = self._slots.get(drive_id)
        if not slot or not slot.disc or slot.disc.lookup is Lookup.UNREADABLE:
            raise Refused("no_disc")
        if slot.busy:
            raise Refused("already_ripping")
        if slot.disc.lookup is not Lookup.LOOKING:
            again = self._look_up(slot, slot.disc, None)
            slot.identifying = asyncio.create_task(_ignoring_answer(again))
        if slot.identifying:
            await asyncio.wait({slot.identifying})
        if not slot.disc:
            raise Refused("no_disc")
        return slot.disc.lookup

    async def search(
        self, drive_id: str, barcode: str, artist: str, album: str
    ) -> list[Found]:
        """Releases that the disc in a drive could be."""
        slot = self._slots.get(drive_id)
        if not slot or not slot.disc or slot.disc.lookup is Lookup.UNREADABLE:
            raise Refused("no_disc")
        try:
            return await self._musicbrainz.search(
                barcode, artist, album, len(slot.disc.track_seconds)
            )
        except LookupFailed as error:
            log.warning("MusicBrainz couldn't be searched: %s", error)
            raise Refused("musicbrainz_unreachable") from error

    async def _found_release(
        self, disc: Disc, release_id: str, disc_number: int
    ) -> Release:
        """A release that someone found by searching."""
        try:
            release = await self._musicbrainz.release(release_id, disc_number)
        except LookupFailed as error:
            log.warning("MusicBrainz couldn't be reached: %s", error)
            raise Refused("musicbrainz_unreachable") from error
        if not release:
            raise Refused("choose_release")
        if len(release.tracks) != len(disc.track_seconds):
            raise Refused("tracks_differ")
        return release

    # --- Rips

    async def start(
        self,
        drive_id: str,
        release_id: str | None = None,
        disc_number: int | None = None,
        details: Details | None = None,
        options: RipOptions | None = None,
        allow_cdr: bool = False,
        already_have: bool = False,
        chosen_by: ChosenBy | None = None,
    ) -> None:
        """Rip a release that matches, one that was found, or with typed details.

        Only a release that was found by searching comes with a disc number.
        """
        slot = self._slots.get(drive_id)
        disc = slot.disc if slot else None
        if not slot or not disc or disc.lookup is Lookup.UNREADABLE:
            raise Refused("no_disc")
        naming = load(self._database, NamingSettings)
        if details or (release_id and disc_number):
            if details:
                release = details.as_release(len(disc.track_seconds))
            else:
                release = await self._found_release(
                    disc, release_id or "", disc_number or 1
                )
            if not already_have:
                have = await self._already_have(disc.id, [release])
                if have:
                    raise Refused("already_have", have[release.id])
            album = _album(disc, release, naming, matched=False)
        elif disc.wanted and not release_id:
            album = _album(disc, disc.wanted, naming, matched=False)
        else:
            wanted = release_id or disc.suggested
            chosen = [r for r in disc.releases if r.id == wanted]
            if not chosen:
                raise Refused("choose_release")
            if chosen[0].id in disc.already_have and not already_have:
                raise Refused("already_have", disc.already_have[chosen[0].id])
            album = _album(disc, chosen[0], naming, matched=True)
            if chosen_by:
                country = ""
                if chosen_by is ChosenBy.COUNTRY:
                    country = load(self._database, RipSettings).country
                album = replace(album, chosen_by=chosen_by, country=country)
        await self._begin(drive_id, disc, album, options, allow_cdr)

    async def retry(self, rip_id: int, options: RipOptions | None) -> None:
        rip = self._undecided(rip_id)
        drive_id = self.drive_with(rip.disc_id)
        disc = self._slots[drive_id].disc if drive_id else None
        if not drive_id or not disc:
            raise Refused("no_disc")
        await self._again(drive_id, disc, rip, options)

    async def _again(
        self, drive_id: str, disc: Disc, rip: Rip, options: RipOptions | None
    ) -> None:
        tracks = tuple(
            t.model_copy(update={"state": TrackState.WAITING}) for t in rip.tracks
        )
        names = _names(rip)
        # The settings may have changed since.
        naming = load(self._database, NamingSettings)
        for release in (*disc.releases, *([rip.album] if rip.album else [])):
            if (release.id or None) == rip.release_id:
                names = name_rip(release, disc.id, naming)
        album = Album(
            rip.release_id,
            rip.title,
            rip.artist,
            tracks,
            names,
            rip.release_group,
            rip.album,
            rip.chosen_by,
            rip.country,
        )
        await self._begin(drive_id, disc, album, options, rip.cdr)

    async def _begin(
        self,
        drive_id: str,
        disc: Disc,
        album: Album,
        options: RipOptions | None,
        allow_cdr: bool,
    ) -> None:
        slot, drive = self._slots[drive_id], self._monitor.get(drive_id)
        if slot.busy:
            raise Refused("already_ripping")
        if not drive or not drive.device or drive.state is not DriveState.DISC_READY:
            raise Refused("no_disc")
        if slot.ejecting:
            raise Refused("no_disc")  # it is on its way out
        if drive.settings.read_offset is None:
            raise Refused("needs_setup")
        slot.starting = True
        try:
            problem = await asyncio.to_thread(self._folders.problem)
            if problem:
                raise Refused(f"folder_{problem}")
            if not slot.disc or slot.disc.id != disc.id:
                raise Refused("no_disc")
            usual = load(self._database, RipSettings)
            order = Order(
                device=drive.device,
                read_offset=drive.settings.read_offset,
                release_id=None if album.release else album.release_id,
                options=options or usual.options,
                allow_cdr=allow_cdr or usual.cdr_without_asking,
                files=_UNNAMED if album.release else album.names.files,
                windows_names=load(self._database, NamingSettings).windows_names,
                drive=None
                if drive.defeats_cache is None
                else Analyzed(
                    drive.vendor, drive.model, drive.revision, drive.defeats_cache
                ),
            )
            previous = slot.rip
            self._leave_card(slot)
            slot.rip = self._store.add(
                Rip(
                    drive_id=drive_id,
                    drive_name=_drive_name(drive),
                    disc_id=disc.id,
                    release_id=album.release_id,
                    release_group=album.group,
                    album=album.release,
                    title=album.title,
                    artist=album.artist,
                    tracks=album.tracks,
                    options=order.options,
                    cdr=order.allow_cdr,
                    chosen_by=album.chosen_by,
                    country=album.country,
                    names=album.names,
                )
            )
            slot.progress = Progress()
            slot.minutes_left = slot.tracks_began = slot.stopping = None
            slot.device = drive.device
            slot.working = asyncio.create_task(self._work(slot, slot.rip, order))
            slot.ripping = asyncio.create_task(self._rip(slot, order, previous))
        finally:
            slot.starting = False
        await self._monitor.announce()

    async def _work(self, slot: Slot, rip: Rip, order: Order) -> int:
        """Run whipper. It has MusicBrainz to itself until it has its answers."""
        await self._musicbrainz.take_turn()
        has_turn = True

        def end_turn() -> None:
            nonlocal has_turn
            if has_turn:
                has_turn = False
                self._musicbrainz.end_turn()

        def changed() -> None:
            if slot.progress.looked_up:
                end_turn()
            self._show_progress(slot)

        too_long = asyncio.get_running_loop().call_later(_LONGEST_TURN, end_turn)
        try:
            place = await asyncio.to_thread(self._folders.prepare, rip.id)
            await asyncio.to_thread(write_settings, place.settings, order)
            return await run_whipper(
                [*self._whipper.command, *arguments(order)],
                place,
                slot.progress,
                changed,
                self._whipper.tell(order.device),
            )
        finally:
            too_long.cancel()
            end_turn()

    def _show_progress(self, slot: Slot) -> None:
        """Tell the page, but only about changes that it shows."""
        rip, progress = slot.rip, slot.progress
        if not rip:
            return
        if progress.current is not None and slot.tracks_began is None:
            slot.tracks_began = time.monotonic()
            self._alerts.tell(
                AlertKind.STARTED,
                "Rip started",
                f"{_album_words(rip)} in {rip.drive_name}.",
            )
        tracks = tuple(
            t.model_copy(update={"file": progress.files.get(t.number, t.file)})
            for t in self._with_states(rip, progress.tracks)
        )
        minutes = self._estimate(slot, tracks)
        shown = (minutes, progress.current, progress.attempt)
        if tracks != rip.tracks:
            slot.rip = rip.model_copy(update={"tracks": tracks})
            self._store.save(slot.rip)
        elif shown == slot.shown:
            return
        slot.minutes_left = minutes
        slot.shown = shown
        self._announce()

    @staticmethod
    def _with_states(rip: Rip, states: Mapping[int, TrackState]) -> tuple[Track, ...]:
        return tuple(
            t.model_copy(update={"state": states.get(t.number, t.state)})
            for t in rip.tracks
        )

    @staticmethod
    def _estimate(slot: Slot, tracks: tuple[Track, ...]) -> int | None:
        if slot.tracks_began is None:
            return None
        total = sum(track.seconds for track in tracks) or 1
        done = 0.0 + sum(track.seconds for track in tracks if track.state in _DONE)
        for track in tracks:
            if track.number == slot.progress.current:
                done += track.seconds * slot.progress.fraction
        if done / total < _ENOUGH_TO_ESTIMATE:
            return None
        passed = time.monotonic() - slot.tracks_began
        return max(1, math.ceil(passed * (total - done) / done / 60))

    async def _rip(self, slot: Slot, order: Order, previous: Rip | None) -> None:
        """See one rip through, whatever happens."""
        assert slot.working and slot.rip  # noqa: S101 - set just before this starts
        rip_id = slot.rip.id
        self._detector.hold(order.device)
        ended = False
        try:
            code: int | None = None
            try:
                code = await slot.working
            except asyncio.CancelledError:
                if not slot.stopping:
                    raise  # gwhipper itself is stopping
            except OSError as error:
                slot.progress.messages.append(f"whipper couldn't be started: {error}")
            except Exception:
                log.exception("Rip %d ended unexpectedly.", rip_id)
            ended = True
            await self._conclude(slot, order, previous, code)
        except asyncio.CancelledError:
            slot.working.cancel()
            await asyncio.gather(slot.working, return_exceptions=True)
            raise
        except Exception:
            log.exception("The end of rip %d couldn't be handled.", rip_id)
            if slot.rip and slot.rip.state is RipState.RIPPING:
                state, reason = RipState.FAILED, Reason.CANT_MOVE
                slot.rip = slot.rip.model_copy(
                    update={"state": state, "reason": reason}
                )
                self._store.save(slot.rip)
        finally:
            self._detector.release(order.device)
            slot.working = slot.ripping = slot.device = None
            if ended:
                self._later(self._after_rip())

    async def _after_rip(self) -> None:
        await self._check_library_again()
        await self._reload()
        await self._monitor.refresh()

    async def _conclude(
        self, slot: Slot, order: Order, previous: Rip | None, code: int | None
    ) -> None:
        assert slot.rip  # noqa: S101 - a running rip is always on its card
        progress = slot.progress
        rip = slot.rip.model_copy(
            update={"messages": tuple(progress.messages)[-_KEPT_MESSAGES:]}
        )
        refused = progress.is_cdr and code != 0 and not order.allow_cdr
        if slot.stopping is Stopping.CANCELED or refused:
            await asyncio.to_thread(self._folders.clean_up, rip.id)
            done = {"state": RipState.CANCELED, "on_card": False}
            self._store.save(rip.model_copy(update=done))
            slot.rip = None
            if previous and previous.state in UNDECIDED:
                slot.rip = previous
                self._store.save(previous)
            if refused and slot.disc:
                more = {"is_cdr": True, "wanted": rip.album}
                slot.disc = slot.disc.model_copy(update=more)
                if not slot.stopping:
                    self._alerts.tell(
                        AlertKind.CDR,
                        "This is a CD-R",
                        f"{_album_words(rip)} in {rip.drive_name}. The rip waits until "
                        "you choose “Rip anyway” or swap the disc.",
                    )
            return

        files = self._folders.prepared(rip.id).files
        results = await asyncio.to_thread(read_log, files)
        text = await asyncio.to_thread(log_text, files)
        if text:
            self._store.save_log(rip.id, text)
        if results:
            rip = rip.model_copy(update={"tracks": self._with_states(rip, results)})
        slot.rip = rip
        reason: Reason | None = None
        if code == 0 and results:
            reason = await self._finish(slot, rip)
            rip = slot.rip  # its files may have their names by now
        if code != 0 or not results or reason:
            state = RipState.FAILED
            if slot.stopping or await self._is_gone(rip.drive_id, order.device):
                state, reason = RipState.INTERRUPTED, Reason.UNPLUGGED
            reason = reason or self._why(progress, rip)
            slot.rip = await self._set_aside(rip, state, reason)
            self._tell_problem(slot.rip, reason)
        await self._eject(slot, order)

    async def _finish(self, slot: Slot, rip: Rip) -> Reason | None:
        named = _has_names(rip)
        if named:
            try:
                slot.rip = rip = await self._name(rip, self._folders.working)
            except OSError as error:
                log.error("A finished rip couldn't be named: %s", error)
                return Reason.CANT_NAME
        rip = await self._with_cover(rip, self._folders.working)
        try:
            folder = await asyncio.to_thread(
                self._folders.finish, rip.id, _names(rip).folder, named
            )
        except OSError as error:
            log.error("A finished rip couldn't be moved: %s", error)
            return Reason.CANT_MOVE
        if folder is None:
            return Reason.WHIPPER
        state = RipState.FINISHED if named else RipState.PENDING
        done = {"state": state, "folder": folder}
        slot.rip = rip.model_copy(update=done)
        self._store.save(slot.rip)
        self._added(folder, named)
        needs_names = ""
        if not named:
            needs_names = " It still needs track titles, so it waits under Pending."
        self._alerts.tell(
            AlertKind.FINISHED,
            "Rip finished",
            f"{_album_words(rip)} in {rip.drive_name}. {outcome_words(rip.tracks)}"
            f"{needs_names}",
        )
        for earlier in self._store.in_states(UNDECIDED):
            if earlier.disc_id == rip.disc_id:
                try:
                    await self._delete(earlier)
                except (OSError, ValueError) as error:
                    log.error("An earlier failed copy wasn't deleted: %s", error)
        return None

    async def _name(self, rip: Rip, place: Path) -> Rip:
        """Give the files their names and tags, unless whipper already did."""
        if not rip.album:
            return rip
        folder = await asyncio.to_thread(self._folders.album, rip.id, rip.folder, place)
        if not folder:
            raise FileNotFoundError("The folder of the rip is gone")
        files = await asyncio.to_thread(
            name_files,
            folder,
            rip.album,
            rip.disc_id,
            _names(rip).files,
            load(self._database, NamingSettings).windows_names,
        )
        tracks = tuple(
            t.model_copy(update={"file": files.get(t.number, t.file)})
            for t in rip.tracks
        )
        return rip.model_copy(update={"tracks": tracks})

    async def _with_cover(self, rip: Rip, place: Path) -> Rip:
        """Add cover art, unless whipper already did.

        whipper only looks for the release's own, and only if it matches the disc ID.
        The history mentions it if there is none.
        """
        cover_art = rip.options.cover_art
        if not rip.release_id or cover_art is CoverArt.OFF:
            return rip
        try:
            album = await asyncio.to_thread(
                self._folders.album, rip.id, rip.folder, place
            )
            missing = album and not await asyncio.to_thread(has_cover, album)
            if album and missing:
                cover = await self._find_cover(rip.release_id, rip.release_group)
                if cover:
                    await asyncio.to_thread(add_cover, album, cover_art, cover)
                    missing = False
        except (OSError, ValueError) as error:
            log.warning("The cover art couldn't be added: %s", error)
            return rip
        return rip.model_copy(update={"no_cover": bool(missing)})

    def _added(self, folder: str | None, named: bool) -> None:
        if folder and named and self._library:
            self._library.add(tuple(folder.split("/")))

    async def _is_gone(self, drive_id: str, device: str) -> bool:
        await self._monitor.refresh()
        drive = self._monitor.get(drive_id)
        return drive is None or drive.device != device

    @staticmethod
    def _why(progress: Progress, rip: Rip) -> Reason:
        if progress.no_details:
            return Reason.NO_DETAILS
        if progress.reads_differ:
            return Reason.READS_DIFFER
        if any(track.state is TrackState.FAILED for track in rip.tracks):
            return Reason.TRACKS_UNREADABLE
        return Reason.WHIPPER

    async def _set_aside(self, rip: Rip, state: RipState, reason: Reason) -> Rip:
        """Keep what was ripped until someone decides about it."""
        folder = None
        if reason is not Reason.CANT_MOVE:
            try:
                folder = await asyncio.to_thread(
                    self._folders.set_aside, rip.id, _names(rip).folder
                )
            except OSError as error:
                # The files stay in the working folder, and can still be kept.
                log.error("A failed rip couldn't be moved: %s", error)
        unfinished = {
            t.number: TrackState.WAITING
            for t in rip.tracks
            if t.state is TrackState.RIPPING
        }
        rip = rip.model_copy(
            update={
                "state": state,
                "reason": reason,
                "folder": folder,
                "tracks": self._with_states(rip, unfinished),
            }
        )
        self._store.save(rip)
        # Before anyone sees the result, so that "Keep it anyway" is there at once.
        unmoved = await asyncio.to_thread(self._folders.has_work, rip.id)
        if folder or unmoved:
            self._with_files.add(rip.id)
        return rip

    def _tell_problem(self, rip: Rip, reason: Reason) -> None:
        album = f"{_album_words(rip)} in {rip.drive_name}."
        if reason in (Reason.UNPLUGGED, Reason.RESTARTED):
            why = {
                Reason.UNPLUGGED: "The drive was unplugged.",
                Reason.RESTARTED: "gwhipper was restarted.",
            }[reason]
            self._alerts.tell(
                AlertKind.INTERRUPTED, "Rip interrupted", f"{album} {why}"
            )
            return
        failed = [t.number for t in rip.tracks if t.state is TrackState.FAILED]
        why = {
            Reason.CANT_MOVE: "The files couldn't be moved out of the working folder.",
            Reason.CANT_NAME: "The files couldn't be named and tagged.",
            Reason.NO_DETAILS: "whipper couldn't get this release from MusicBrainz.",
        }.get(reason, "whipper stopped with an error.")
        if failed and reason not in (Reason.CANT_MOVE, Reason.CANT_NAME):
            why = f"{_tracks_words(failed)} couldn't be read."
        self._alerts.tell(AlertKind.FAILED, "Rip failed", f"{album} {why}")

    async def _eject(self, slot: Slot, order: Order) -> None:
        assert slot.rip  # noqa: S101 - called right after a rip
        wanted = {
            RipState.FINISHED: {Eject.SUCCESS, Eject.ALWAYS},
            RipState.PENDING: {Eject.SUCCESS, Eject.ALWAYS},
            RipState.FAILED: {Eject.FAILURE, Eject.ALWAYS},
        }.get(slot.rip.state, set())
        if order.options.eject in wanted:
            try:
                await asyncio.to_thread(self._detector.eject, order.device)
            except Exception as error:
                log.warning("%s couldn't eject its disc: %s", order.device, error)

    # --- What people decide

    # --- Analyzing a drive

    def set_up(self, drive_id: str, waiting: bool) -> None:
        """Someone is about to put a CD in for the analysis, or changed their mind."""
        slot = self._slots.get(drive_id)
        if slot:
            until = time.monotonic() + _SETTING_UP_SECONDS if waiting else 0.0
            slot.setting_up_until = until

    async def analyze(self, drive_id: str) -> int:
        """Start "whipper drive analyze". Returns the number of this analysis."""
        slot, drive = self._slots.get(drive_id), self._monitor.get(drive_id)
        if slot and slot.busy:
            raise Refused("already_ripping")
        if not slot or not drive or not drive.device or slot.ejecting:
            raise Refused("no_disc")
        if drive.state is not DriveState.DISC_READY:
            raise Refused("no_disc")
        if drive.needs_setup:
            raise Refused("needs_setup")
        number = slot.analysis.number + 1 if slot.analysis else 1
        slot.analysis = Analysis(number=number, state=AnalysisState.RUNNING)
        slot.device = drive.device
        slot.analyzing = asyncio.create_task(self._analyze(slot, drive, number))
        await self._monitor.announce()
        return number

    async def _analyze(self, slot: Slot, drive: DriveView, number: int) -> None:
        assert drive.device  # noqa: S101 - checked before it started
        defeats: bool | None = None
        state = AnalysisState.FAILED
        try:
            if slot.identifying and not slot.identifying.done():
                # Two programs shouldn't read the same disc.
                await asyncio.wait({slot.identifying}, timeout=_LONGEST_TURN)
            async with asyncio.timeout(_LONGEST_ANALYSIS):
                defeats = await analyze(
                    self._whipper.command,
                    drive.device,
                    self._whipper.tell(drive.device),
                )
            if defeats is not None:
                await asyncio.to_thread(
                    self._drives.set_defeats_cache, drive.id, defeats
                )
                state = AnalysisState.DONE
        except asyncio.CancelledError:
            state = AnalysisState.CANCELED
            raise
        except Exception:
            log.exception("%s couldn't be analyzed", drive.device)
        finally:
            slot.analysis = Analysis(number=number, state=state)
            slot.analyzing = None
            slot.setting_up_until = 0.0
            self._announce()
        await self._monitor.refresh()
        if state is AnalysisState.FAILED:
            self._tell_disc_problem(
                drive, "Can't analyze drive", "Try again, or use another CD."
            )

    async def cancel_analysis(self, drive_id: str) -> None:
        slot = self._slots.get(drive_id)
        if not slot or not slot.analyzing:
            raise Refused("already_done")
        slot.analyzing.cancel()
        await asyncio.wait({slot.analyzing}, timeout=_SECONDS_TO_CANCEL)

    async def eject(self, drive_id: str) -> None:
        """Open the tray, unless a rip needs the disc."""
        slot, drive = self._slots.get(drive_id), self._monitor.get(drive_id)
        if slot and slot.busy:
            raise Refused("already_ripping")
        if not slot or not drive or not drive.device or drive.state not in _HOLDING:
            raise Refused("no_disc")
        if slot.ejecting:
            return  # a second press
        slot.ejecting = True
        try:
            await asyncio.to_thread(self._detector.eject, drive.device)
        except Exception as error:
            log.warning("%s couldn't eject its disc: %s", drive.device, error)
            raise Refused("cant_eject") from error
        finally:
            slot.ejecting = False
        await self._monitor.refresh()

    async def cancel(self, rip_id: int) -> None:
        for slot in self._slots.values():
            if slot.rip and slot.rip.id == rip_id and slot.ripping and slot.working:
                if slot.working.done() or slot.stopping:
                    raise Refused("already_done")
                slot.stopping = Stopping.CANCELED
                slot.working.cancel()
                await asyncio.wait({slot.ripping}, timeout=_SECONDS_TO_CANCEL)
                return
        raise Refused("already_done")

    async def clear(self, rip_id: int) -> None:
        """Take a finished rip off its card."""
        for slot in self._slots.values():
            if (
                slot.rip
                and slot.rip.id == rip_id
                and slot.rip.state in DONE
                and not slot.busy
            ):
                self._leave_card(slot)
                await self._monitor.announce()
                return
        raise Refused("already_done")

    def _undecided(self, rip_id: int) -> Rip:
        for rip in self.undecided:
            if rip.id == rip_id:
                return rip
        raise Refused("already_done")

    async def keep(self, rip_id: int) -> None:
        rip = self._undecided(rip_id)
        if not self.has_files(rip):
            raise Refused("no_files")
        self.undecided.remove(rip)  # so that a second press finds nothing
        wanted, named = _names(rip).folder, _has_names(rip)
        incomplete = named and self._is_marked(rip)
        folder: str | None
        try:
            if named:
                rip = await self._name(rip, self._folders.failed)
                rip = await self._with_cover(rip, self._folders.failed)
                self._store.save(rip)
            if rip.folder:
                folder = await asyncio.to_thread(
                    self._folders.keep, rip.folder, wanted, named, incomplete
                )
            else:
                folder = await asyncio.to_thread(
                    self._folders.finish, rip.id, wanted, named, incomplete
                )
        except (OSError, ValueError) as error:
            log.error("A failed rip couldn't be kept: %s", error)
            await self._reload()
            raise Refused("cant_move") from error
        state = RipState.KEPT if named else RipState.PENDING
        self._decided(rip.model_copy(update={"state": state, "folder": folder}))
        self._added(folder, named)
        await self._check_library_again()
        await self._reload()

    def _is_marked(self, rip: Rip) -> bool:
        """Does its folder say "(incomplete)"? That means that tracks are missing."""
        return load(self._database, RipSettings).mark_incomplete and any(
            track.state in _MISSING for track in rip.tracks
        )

    async def set_details(self, rip_id: int, details: Details) -> None:
        """Names that were typed during or after a rip.

        A pending rip goes to the library once it has all of them.
        """
        naming = load(self._database, NamingSettings)
        for slot in self._slots.values():
            if slot.rip and slot.rip.id == rip_id and slot.ripping:
                if slot.rip.release_id:
                    raise Refused("already_done")
                if slot.working and not slot.working.done():
                    slot.rip = _with_details(slot.rip, details, naming)
                    self._store.save(slot.rip)
                    await self._monitor.announce()
                    return
                await asyncio.wait({slot.ripping})  # it is being put away
        rip = self._store.get(rip_id)
        waiting = UNDECIDED | {RipState.PENDING}
        if not rip or rip.release_id or rip.state not in waiting:
            raise Refused("already_done")
        if rip_id in self._completing:
            raise Refused("already_done")
        rip = _with_details(rip, details, naming)
        if rip.state is RipState.PENDING and _has_names(rip):
            await self._complete(rip)
        else:
            self._replace(rip)
            await self._reload()

    async def move_to_library(self, rip_id: int) -> None:
        """A pending rip, even if track titles are missing."""
        rip = self._store.get(rip_id)
        if not rip or rip.state is not RipState.PENDING or rip_id in self._completing:
            raise Refused("already_done")
        if not rip.album:
            raise Refused("needs_details")
        await self._complete(rip)

    async def _complete(self, rip: Rip) -> None:
        self._completing.add(rip.id)
        try:
            self._replace(rip)  # so that nothing that was typed is lost
            rip = await self._name(rip, self._folders.pending)
            self._replace(rip)
            folder = await asyncio.to_thread(
                self._folders.complete,
                rip.folder or "",
                _names(rip).folder,
                self._is_marked(rip),
            )
            missing = any(track.state in _MISSING for track in rip.tracks)
            state = RipState.KEPT if missing else RipState.FINISHED
            self._replace(rip.model_copy(update={"state": state, "folder": folder}))
        except (OSError, ValueError) as error:
            log.error("A pending rip couldn't be moved: %s", error)
            await self._reload()
            raise Refused("cant_move") from error
        finally:
            self._completing.discard(rip.id)
        self._added(folder, True)
        await self._check_library_again()
        await self._reload()

    def _replace(self, rip: Rip) -> None:
        """Save changes to a rip. If it's on a card, it stays there."""
        now = self._store.get(rip.id)
        on_card = now is not None and now.on_card
        if rip.state is RipState.KEPT:
            on_card = False
        rip = rip.model_copy(update={"on_card": on_card})
        self._store.save(rip)
        for slot in self._slots.values():
            if slot.rip and slot.rip.id == rip.id:
                slot.rip = rip if on_card else None

    async def delete(self, rip_id: int) -> None:
        rip = next((r for r in self.pending if r.id == rip_id), None)
        if rip:
            if rip_id in self._completing:
                raise Refused("already_done")
            self.pending.remove(rip)
        else:
            rip = self._undecided(rip_id)
            self.undecided.remove(rip)
        try:
            await self._delete(rip)
        except (OSError, ValueError) as error:
            log.error("A rip couldn't be deleted: %s", error)
            raise Refused("cant_delete") from error
        finally:
            await self._reload()

    async def _delete(self, rip: Rip) -> None:
        if rip.folder:
            pending = rip.state is RipState.PENDING
            await asyncio.to_thread(self._folders.delete, rip.folder, pending)
        await asyncio.to_thread(self._folders.discard, rip.id)
        self._decided(
            rip.model_copy(update={"state": RipState.DELETED, "folder": None})
        )

    def _decided(self, rip: Rip) -> None:
        self._store.save(rip.model_copy(update={"on_card": False}))
        for slot in self._slots.values():
            if slot.rip and slot.rip.id == rip.id:
                slot.rip = None
