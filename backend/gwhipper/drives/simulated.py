"""Pretend drives, for development, automated tests and demo mode."""

import threading
from dataclasses import replace

from gwhipper.drives.model import DetectedDrive, DriveState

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
