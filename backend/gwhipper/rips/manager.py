"""Knows what is in each drive, and runs the rips."""

import asyncio
import logging
import math
import time
from collections.abc import Callable, Coroutine, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from gwhipper.database import Database
from gwhipper.discs.toc import Toc
from gwhipper.drives.detector import Detector
from gwhipper.drives.model import DriveState, DriveView
from gwhipper.drives.monitor import DriveMonitor
from gwhipper.library.index import LibraryIndex, read_library
from gwhipper.library.names import Names, folder_name, name_rip, name_unknown
from gwhipper.metadata.model import Release
from gwhipper.metadata.musicbrainz import LookupFailed
from gwhipper.notify import AlertKind, Alerts
from gwhipper.rips.folders import Folders
from gwhipper.rips.model import UNDECIDED, Reason, Rip, RipState, Track, TrackState
from gwhipper.rips.store import RipStore
from gwhipper.settings import Eject, NamingSettings, RipOptions, RipSettings, load
from gwhipper.whipper.command import Order, arguments, write_settings
from gwhipper.whipper.log import read_log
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
# How much must be read before the time left can be estimated.
_ENOUGH_TO_ESTIMATE = 0.02
# whipper is certainly done with MusicBrainz by then.
_LONGEST_TURN = 60.0
_SECONDS_TO_CANCEL = 20.0
# How long the names of the library's folders are remembered.
_LIBRARY_SECONDS = 600.0
# Only say that the library is being checked if it takes this long.
_LIBRARY_PATIENCE = 0.5


class Refused(Exception):
    """Something can't be done now. The reason is a word that the page explains."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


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
    releases: tuple[Release, ...] = ()
    is_cdr: bool = False  # known once whipper has refused it
    already_have: dict[str, str] = {}  # release ID: folder in the library
    checking_library: bool = False


class MusicBrainzLike(Protocol):
    async def look_up(self, disc_id: str) -> list[Release]: ...
    async def take_turn(self) -> None: ...
    def end_turn(self) -> None: ...


@dataclass(frozen=True)
class Whipper:
    """How to start whipper, and what else to tell it about a drive's disc."""

    command: tuple[str, ...]
    tell: Callable[[str], Mapping[str, str]] = lambda _: {}


@dataclass(frozen=True)
class Album:
    """What a rip is called, whether or not MusicBrainz knows it."""

    release_id: str | None
    title: str
    artist: str
    tracks: tuple[Track, ...]
    names: Names


def _unknown_album(disc: Disc) -> Album:
    tracks = tuple(
        Track(number=n, title=f"Unknown Track {n}", artist="", seconds=seconds)
        for n, seconds in enumerate(disc.track_seconds, start=1)
    )
    return Album(None, "Unknown disc", "", tracks, name_unknown(disc.id))


def _known_album(disc: Disc, release: Release, settings: NamingSettings) -> Album:
    named = list(release.tracks) + [None] * len(disc.track_seconds)
    tracks = tuple(
        Track(
            number=n,
            title=track.title if track else f"Track {n}",
            artist=track.artist if track else release.artist,
            seconds=seconds,
        )
        for n, (track, seconds) in enumerate(
            zip(named, disc.track_seconds, strict=False), start=1
        )
    )
    title = release.title
    if release.disc_total > 1:
        title += f" (Disc {release.disc_number} of {release.disc_total})"
    names = name_rip(release, disc.id, settings)
    return Album(release.id, title, release.artist, tracks, names)


def _names(rip: Rip) -> Names:
    """What a rip should be called. The oldest ones were saved without it."""
    if rip.names:
        return rip.names
    if rip.release_id is None:
        return name_unknown(rip.disc_id)
    folder = rip.folder or folder_name(f"{rip.artist} - {rip.title}", windows=True)
    return Names(folder=folder, files="%t. %n")


class Stopping(StrEnum):
    CANCELED = "canceled"
    UNPLUGGED = "unplugged"


class Slot:
    """What gwhipper knows about one drive's disc and rip."""

    def __init__(self) -> None:
        self.has_disc: bool | None = None  # None until the first look
        self.not_audio: bool | None = None  # the same, for a disc without music
        self.disc: Disc | None = None
        self.rip: Rip | None = None  # the one on the drive's card
        self.identifying: asyncio.Task[None] | None = None
        self.ripping: asyncio.Task[None] | None = None
        self.working: asyncio.Task[int] | None = None  # whipper itself
        self.starting = False
        self.stopping: Stopping | None = None
        self.device: str | None = None  # that is being ripped from
        self.progress = Progress()
        self.minutes_left: int | None = None
        self.tracks_began: float | None = None
        self.shown: tuple[int | None, int | None, int] | None = None

    @property
    def busy(self) -> bool:
        return self.starting or self.ripping is not None


def _drive_name(drive: DriveView) -> str:
    return drive.settings.name or f"{drive.vendor} {drive.model}".strip()


def _album_words(rip: Rip) -> str:
    return f"{rip.title} by {rip.artist}" if rip.artist else rip.title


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
    ) -> None:
        self._database = database
        self._monitor = monitor
        self._detector = detector
        self._folders = folders
        self._musicbrainz = musicbrainz
        self._whipper = whipper
        self._alerts = alerts
        self._store = RipStore(database)
        self._slots: dict[str, Slot] = {}
        self._background: set[asyncio.Task[None]] = set()
        self.undecided: list[Rip] = []  # the "Failed rips" page, newest first
        self._with_files: set[int] = set()
        self._library: LibraryIndex | None = None
        self._library_read_at = 0.0
        self._reading: asyncio.Task[LibraryIndex | None] | None = None
        monitor.on_look = self._drives_seen

    # --- Starting and stopping gwhipper

    async def recover(self) -> None:
        """Rips that were running when gwhipper stopped are now interrupted."""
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
            for task in (slot.identifying, slot.ripping)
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
        return rip.id in self._with_files

    async def track_file(self, rip_id: int, number: int) -> Path | None:
        """A track to listen to, from a rip that the page still shows."""
        shown = [slot.rip for slot in self._slots.values() if slot.rip]
        for rip in shown + self.undecided:
            if rip.id == rip_id and rip.state is not RipState.RIPPING:
                place = self._folders.library
                if rip.state in UNDECIDED:
                    place = self._folders.failed
                elif rip.release_id is None:
                    place = self._folders.unknown
                name = next((t.file for t in rip.tracks if t.number == number), None)
                try:
                    return await asyncio.to_thread(
                        self._folders.track, rip.id, rip.folder, place, number, name
                    )
                except (OSError, ValueError) as error:
                    log.warning("Track %d can't be played: %s", number, error)
                    return None
        return None

    async def _reload(self) -> None:
        self.undecided = self._store.in_states(UNDECIDED)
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
            if slot.working:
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
                    slot.has_disc = True
                    slot.identifying = asyncio.create_task(
                        self._identify(slot, drive, new)
                    )
            elif drive.state in _EMPTY:
                slot.has_disc = False
                self._forget_disc(slot)
                not_audio = drive.state is DriveState.NOT_AUDIO
                if not_audio and slot.not_audio is False:
                    self._tell_disc_problem(
                        drive, "Not an audio CD", "Swap it for an audio CD."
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

    async def _identify(self, slot: Slot, drive: DriveView, new: bool) -> None:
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
            id=toc.disc_id, track_seconds=toc.track_seconds, lookup=Lookup.LOOKING
        )
        rip = slot.rip
        if rip and (rip.disc_id != disc.id or (new and rip.state is RipState.FINISHED)):
            self._leave_card(slot)
        await self._look_up(slot, disc, drive if new and not slot.rip else None)

    async def _look_up(self, slot: Slot, disc: Disc, tell: DriveView | None) -> None:
        slot.disc = disc.model_copy(update={"lookup": Lookup.LOOKING})
        await self._monitor.announce()
        releases: list[Release] = []
        try:
            releases = await self._musicbrainz.look_up(disc.id)
            lookup = Lookup.FOUND if releases else Lookup.NONE
        except LookupFailed as error:
            log.warning("MusicBrainz couldn't be reached: %s", error)
            lookup = Lookup.OFFLINE
        found = {"lookup": lookup, "releases": tuple(releases)}
        disc = disc.model_copy(update=found)
        checking = asyncio.create_task(self._already_have(disc))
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
        if tell and have and len(releases) == 1 and not slot.busy:
            album = f"{releases[0].title} by {releases[0].artist}"
            self._alerts.tell(
                AlertKind.ALREADY_HAVE,
                "You may already have this",
                f"{album} in {_drive_name(tell)}. Your library has "
                f"{have[releases[0].id]}. Swap the disc, or choose “Rip anyway”.",
            )

    def _tell_lookup(self, disc: Disc, tell: DriveView | None) -> None:
        releases, lookup = disc.releases, disc.lookup
        if tell and len(releases) > 1:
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
                "You can rip it as an unknown disc.",
            )
        elif tell and lookup is Lookup.OFFLINE:
            self._tell_disc_problem(
                tell,
                "Can't look up disc",
                "MusicBrainz can't be reached. Look it up again, or rip it as an "
                "unknown disc.",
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

    async def _already_have(self, disc: Disc) -> dict[str, str]:
        """The folder that may already hold each release."""
        if not disc.releases:
            return {}
        for folder in self._store.folders_of(disc.id):
            if await asyncio.to_thread(self._folders.in_library, folder):
                return dict.fromkeys((r.id for r in disc.releases), folder)
        library = await self._start_reading()
        if not library:
            return {}

        def find() -> dict[str, str]:
            found = {r.id: library.find(r) for r in disc.releases}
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
                have = await self._already_have(disc)
                if slot.disc is disc:
                    slot.disc = disc.model_copy(update={"already_have": have})

    def _tell_disc_problem(self, drive: DriveView, title: str, advice: str) -> None:
        """The disc waits for someone, who may not be watching the page."""
        self._alerts.tell(
            AlertKind.DISC_PROBLEM, title, f"The disc in {_drive_name(drive)}. {advice}"
        )

    def look_up_again(self, drive_id: str) -> None:
        slot = self._slots.get(drive_id)
        if not slot or not slot.disc or slot.disc.lookup is Lookup.UNREADABLE:
            raise Refused("no_disc")
        if slot.busy:
            raise Refused("already_ripping")
        if slot.disc.lookup is not Lookup.LOOKING:
            slot.identifying = asyncio.create_task(self._look_up(slot, slot.disc, None))

    # --- Rips

    async def start(
        self,
        drive_id: str,
        release_id: str | None,
        unknown: bool,
        options: RipOptions | None,
        allow_cdr: bool,
        already_have: bool = False,
    ) -> None:
        slot = self._slots.get(drive_id)
        disc = slot.disc if slot else None
        if not slot or not disc or disc.lookup is Lookup.UNREADABLE:
            raise Refused("no_disc")
        if unknown:
            album = _unknown_album(disc)
        else:
            chosen = [r for r in disc.releases if r.id == release_id]
            if release_id is None and len(disc.releases) == 1:
                chosen = list(disc.releases)
            if not chosen:
                raise Refused("choose_release")
            if chosen[0].id in disc.already_have and not already_have:
                raise Refused("already_have")
            naming = load(self._database, NamingSettings)
            album = _known_album(disc, chosen[0], naming)
        await self._begin(drive_id, disc, album, options, allow_cdr)

    async def retry(self, rip_id: int, options: RipOptions | None) -> None:
        rip = self._undecided(rip_id)
        drive_id = self.drive_with(rip.disc_id)
        disc = self._slots[drive_id].disc if drive_id else None
        if not drive_id or not disc:
            raise Refused("no_disc")
        tracks = tuple(
            t.model_copy(update={"state": TrackState.WAITING}) for t in rip.tracks
        )
        names = _names(rip)
        for release in disc.releases:
            if release.id == rip.release_id:  # the settings may have changed since
                naming = load(self._database, NamingSettings)
                names = name_rip(release, disc.id, naming)
        album = Album(rip.release_id, rip.title, rip.artist, tracks, names)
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
                release_id=album.release_id,
                options=options or usual.options,
                allow_cdr=allow_cdr or usual.cdr_without_asking,
                files=album.names.files,
                windows_names=load(self._database, NamingSettings).windows_names,
            )
            previous = slot.rip
            self._leave_card(slot)
            slot.rip = self._store.add(
                Rip(
                    drive_id=drive_id,
                    drive_name=_drive_name(drive),
                    disc_id=disc.id,
                    release_id=album.release_id,
                    title=album.title,
                    artist=album.artist,
                    tracks=album.tracks,
                    options=order.options,
                    cdr=order.allow_cdr,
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
        rip = slot.rip.model_copy(update={"messages": tuple(progress.messages)})
        if slot.stopping is Stopping.CANCELED or progress.is_cdr:
            await asyncio.to_thread(self._folders.clean_up, rip.id)
            done = {"state": RipState.CANCELED, "on_card": False}
            self._store.save(rip.model_copy(update=done))
            slot.rip = None
            if previous and previous.state in UNDECIDED:
                slot.rip = previous
                self._store.save(previous)
            if progress.is_cdr and slot.disc:
                slot.disc = slot.disc.model_copy(update={"is_cdr": True})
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
        if results:
            rip = rip.model_copy(update={"tracks": self._with_states(rip, results)})
        slot.rip = rip
        reason: Reason | None = None
        if code == 0 and results:
            reason = await self._finish(slot, rip)
        if code != 0 or not results or reason:
            state = RipState.FAILED
            if slot.stopping or await self._is_gone(rip.drive_id, order.device):
                state, reason = RipState.INTERRUPTED, Reason.UNPLUGGED
            reason = reason or self._why(progress, rip)
            slot.rip = await self._set_aside(rip, state, reason)
            self._tell_problem(slot.rip, reason)
        await self._eject(slot, order)

    async def _finish(self, slot: Slot, rip: Rip) -> Reason | None:
        known = rip.release_id is not None
        try:
            folder = await asyncio.to_thread(
                self._folders.finish, rip.id, _names(rip).folder, known
            )
        except OSError as error:
            log.error("A finished rip couldn't be moved: %s", error)
            return Reason.CANT_MOVE
        if folder is None:
            return Reason.WHIPPER
        done = {"state": RipState.FINISHED, "folder": folder}
        slot.rip = rip.model_copy(update=done)
        self._store.save(slot.rip)
        self._added(folder, known)
        needs_names = "" if known else " It needs names, so it isn't in your library."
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

    def _added(self, folder: str | None, known: bool) -> None:
        if folder and known and self._library:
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
            Reason.NO_DETAILS: "whipper couldn't get this release from MusicBrainz.",
        }.get(reason, "whipper stopped with an error.")
        if failed and reason is not Reason.CANT_MOVE:
            why = f"{_tracks_words(failed)} couldn't be read."
        self._alerts.tell(AlertKind.FAILED, "Rip failed", f"{album} {why}")

    async def _eject(self, slot: Slot, order: Order) -> None:
        assert slot.rip  # noqa: S101 - called right after a rip
        wanted = {
            RipState.FINISHED: {Eject.SUCCESS, Eject.ALWAYS},
            RipState.FAILED: {Eject.FAILURE, Eject.ALWAYS},
        }.get(slot.rip.state, set())
        if order.options.eject in wanted:
            try:
                await asyncio.to_thread(self._detector.eject, order.device)
            except Exception as error:
                log.warning("%s couldn't eject its disc: %s", order.device, error)

    # --- What people decide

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
                and slot.rip.state is RipState.FINISHED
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
        missing = {TrackState.WAITING, TrackState.FAILED}
        incomplete = load(self._database, RipSettings).mark_incomplete and any(
            track.state in missing for track in rip.tracks
        )
        self.undecided.remove(rip)  # so that a second press finds nothing
        wanted, known = _names(rip).folder, rip.release_id is not None
        folder: str | None
        try:
            if rip.folder:
                folder = await asyncio.to_thread(
                    self._folders.keep, rip.folder, wanted, known, incomplete
                )
            else:
                folder = await asyncio.to_thread(
                    self._folders.finish, rip.id, wanted, known, incomplete
                )
        except (OSError, ValueError) as error:
            log.error("A failed rip couldn't be kept: %s", error)
            await self._reload()
            raise Refused("cant_move") from error
        self._decided(rip.model_copy(update={"state": RipState.KEPT, "folder": folder}))
        self._added(folder, known)
        await self._check_library_again()
        await self._reload()

    async def delete(self, rip_id: int) -> None:
        rip = self._undecided(rip_id)
        self.undecided.remove(rip)
        try:
            await self._delete(rip)
        except (OSError, ValueError) as error:
            log.error("A failed rip couldn't be deleted: %s", error)
            raise Refused("cant_delete") from error
        finally:
            await self._reload()

    async def _delete(self, rip: Rip) -> None:
        if rip.folder:
            await asyncio.to_thread(self._folders.delete, rip.folder)
        await asyncio.to_thread(self._folders.discard, rip.id)
        self._decided(
            rip.model_copy(update={"state": RipState.DELETED, "folder": None})
        )

    def _decided(self, rip: Rip) -> None:
        self._store.save(rip.model_copy(update={"on_card": False}))
        for slot in self._slots.values():
            if slot.rip and slot.rip.id == rip.id:
                slot.rip = None
