"""What gwhipper knows about a drive."""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class DriveState(StrEnum):
    NO_DISC = "no_disc"
    TRAY_OPEN = "tray_open"
    READING = "reading"
    DISC_READY = "disc_ready"
    NOT_AUDIO = "not_audio"
    NOT_CONNECTED = "not_connected"
    CANT_OPEN = "cant_open"


class DriveType(StrEnum):
    INTERNAL_FULL = "internal_full"
    INTERNAL_SLIM = "internal_slim"
    EXTERNAL_FULL = "external_full"
    EXTERNAL_SLIM = "external_slim"


@dataclass(frozen=True)
class DetectedDrive:
    """A drive that is connected now."""

    device: str  # such as /dev/sr0. Can change when the drive is replugged.
    vendor: str
    model: str
    revision: str
    serial: str | None
    port: str
    state: DriveState


@dataclass(frozen=True)
class DriveSettings:
    """What a person can choose about a drive."""

    name: str = ""
    location: str = ""
    type: DriveType | None = None
    read_offset: int | None = None


@dataclass(frozen=True)
class SavedDrive:
    """A drive someone has set up, connected or not."""

    id: str
    vendor: str
    model: str
    revision: str
    serial: str | None
    port: str
    settings: DriveSettings
    # Whether whipper can defeat its audio cache. None until it was analyzed.
    defeats_cache: bool | None = None


@dataclass(frozen=True)
class DriveView:
    """One drive as the dashboard shows it."""

    id: str
    device: str | None
    vendor: str
    model: str
    revision: str
    serial: str | None
    port: str
    state: DriveState
    settings: DriveSettings
    saved: bool
    defeats_cache: bool | None = None

    @property
    def needs_setup(self) -> bool:
        return self.settings.read_offset is None


def _hash(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:16]


def _id_by_serial(drive: DetectedDrive) -> str | None:
    if not drive.serial:
        return None
    return _hash("serial", drive.vendor, drive.model, drive.serial)


def _id_by_port(drive: DetectedDrive) -> str:
    return _hash("port", drive.vendor, drive.model, drive.serial or "", drive.port)


def identify(
    detected: Iterable[DetectedDrive], saved: Iterable[SavedDrive]
) -> dict[str, DetectedDrive]:
    """Give every connected drive a lasting id.

    A drive is known by its serial number. Without one, it is known by its port.
    Some cheap adapters all report the same serial number, so drives that share
    one are told apart by port as well.
    """
    drives = list(detected)
    known = {drive.id: drive for drive in saved}
    serial_ids = [_id_by_serial(drive) for drive in drives]
    result: dict[str, DetectedDrive] = {}
    for drive, by_serial in zip(drives, serial_ids, strict=True):
        by_port = _id_by_port(drive)
        if by_serial is None or by_port in known:
            result[by_port] = drive
        elif serial_ids.count(by_serial) == 1 or (
            by_serial in known and known[by_serial].port == drive.port
        ):
            result[by_serial] = drive
        else:
            result[by_port] = drive
    return result
