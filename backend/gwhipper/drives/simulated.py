"""Pretend drives, for development, automated tests and demo mode."""

import threading
from dataclasses import replace

from gwhipper.discs.toc import Toc
from gwhipper.drives.model import DetectedDrive, DriveState
from gwhipper.simulation import DiscKind, SimulatedDisc, make_disc

_MODELS = [
    ("SIMULAT", "BD-RE SLIM 10", "1.02"),
    ("SIMULAT", "BD-RE SLIM 10", "1.02"),  # identical on purpose
    ("SIMULAT", "DVD-RW TOWER 24", "3.00"),
    ("SIMULAT", "CD-ROM CLASSIC", "0.9"),
]


class SimulatedDetector:
    def __init__(self, count: int = 3) -> None:
        self._lock = threading.Lock()
        self._unplugged: set[str] = set()
        self._drives: dict[str, DetectedDrive] = {}
        self._discs: dict[str, SimulatedDisc] = {}  # by device
        self._inserted = 0
        for n in range(count):
            vendor, model, revision = _MODELS[n % len(_MODELS)]
            serial = f"SIM{n:04d}"
            self._drives[serial] = DetectedDrive(
                device=f"/dev/sr{n}",
                vendor=vendor,
                model=model,
                revision=revision,
                serial=serial,
                port=f"simulated/{n + 1}",
                state=DriveState.NO_DISC,
            )

    def detect(self) -> list[DetectedDrive]:
        with self._lock:
            return [d for s, d in self._drives.items() if s not in self._unplugged]

    def hold(self, device: str) -> None:
        return

    def release(self, device: str) -> None:
        return

    def insert(self, serial: str, kind: DiscKind | None) -> None:
        """None means the last disc again. A drive that had none gets a new one."""
        with self._lock:
            drive = self._drives[serial]
            if kind or drive.device not in self._discs:
                new = make_disc(kind or DiscKind.ONE_MATCH, self._inserted)
                self._discs[drive.device] = new
                self._inserted += 1
            self._drives[serial] = replace(drive, state=DriveState.DISC_READY)

    def disc(self, device: str) -> SimulatedDisc:
        with self._lock:
            if device not in self._discs:
                raise OSError("There is no disc in this simulated drive")
            return self._discs[device]

    def disc_in(self, serial: str) -> SimulatedDisc:
        with self._lock:
            return self._discs[self._drives[serial].device]

    def read_toc(self, device: str) -> Toc:
        return self.disc(device).toc

    def read_barcode(self, device: str) -> str:
        return self.disc(device).barcode

    def eject(self, device: str) -> None:
        serial = next(s for s, d in self._drives.items() if d.device == device)
        self.set_state(serial, DriveState.TRAY_OPEN)

    def set_state(self, serial: str, state: DriveState) -> None:
        with self._lock:
            self._drives[serial] = replace(self._drives[serial], state=state)

    def unplug(self, serial: str) -> None:
        with self._lock:
            if serial not in self._drives:
                raise KeyError(serial)
            self._unplugged.add(serial)

    def plug_in(self, serial: str) -> None:
        with self._lock:
            self._drives[serial] = replace(
                self._drives[serial], state=DriveState.NO_DISC
            )
            self._unplugged.discard(serial)
