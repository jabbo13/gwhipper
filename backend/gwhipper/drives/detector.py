"""Finds the optical drives on a Linux machine and reads their state.

This reads the kernel's hardware list, asks each drive for its state and its disc's
table of contents, and ejects discs. It doesn't involve whipper.
"""

import errno
import os
import re
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path
from typing import Protocol

from gwhipper.discs.barcode import read_barcode
from gwhipper.discs.toc import Toc, read_toc
from gwhipper.drives.model import DetectedDrive, DriveState

# From the kernel's include/uapi/linux/cdrom.h
_CDROM_DRIVE_STATUS = 0x5326
_CDROM_DISC_STATUS = 0x5327
_CDSL_CURRENT = 0x7FFFFFFF
_DRIVE_STATES = {
    1: DriveState.NO_DISC,
    2: DriveState.TRAY_OPEN,
    3: DriveState.READING,
}
_DISC_OK = 4
_DATA_ONLY_DISCS = {101, 102, 103, 104}

# Parts of a hardware path that are numbered in the order things were plugged in.
_CHANGING_PARTS = re.compile(r"host\d+|target\d+:.*|\d+:\d+:\d+:\d+")
_STATE_TIMEOUT = 3.0
_EJECT_TIMEOUT = 30.0


class Detector(Protocol):
    def detect(self) -> list[DetectedDrive]: ...

    def hold(self, device: str) -> None:
        """Leave a drive alone while whipper is using it."""

    def release(self, device: str) -> None: ...

    def read_toc(self, device: str) -> Toc: ...

    def read_barcode(self, device: str) -> str: ...

    def eject(self, device: str) -> None: ...


def _read(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def read_state(device: str) -> DriveState:
    """Ask a drive what is in it."""
    import fcntl

    try:
        fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as error:
        if error.errno in (errno.ENXIO, errno.ENODEV):
            return DriveState.NOT_CONNECTED
        return DriveState.CANT_OPEN
    try:
        status = fcntl.ioctl(fd, _CDROM_DRIVE_STATUS, _CDSL_CURRENT)
        if status != _DISC_OK:
            return _DRIVE_STATES.get(status, DriveState.NO_DISC)
        if fcntl.ioctl(fd, _CDROM_DISC_STATUS, 0) in _DATA_ONLY_DISCS:
            return DriveState.NOT_AUDIO
        return DriveState.DISC_READY
    except OSError:
        return DriveState.CANT_OPEN
    finally:
        os.close(fd)


class LinuxDetector:
    def __init__(self, sys_dir: Path, device_dir: Path) -> None:
        self._block = sys_dir / "class" / "block"
        self._devices = device_dir
        self._pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="drive")
        self._asking: dict[str, Future[DriveState]] = {}
        self._held: set[str] = set()

    def hold(self, device: str) -> None:
        self._held.add(device)

    def release(self, device: str) -> None:
        self._held.discard(device)

    def read_toc(self, device: str) -> Toc:
        return read_toc(device)

    def read_barcode(self, device: str) -> str:
        return read_barcode(device)

    def eject(self, device: str) -> None:
        subprocess.run(  # noqa: S603 - no shell, and gwhipper found the device itself
            ["/usr/bin/eject", device],
            check=True,
            capture_output=True,
            timeout=_EJECT_TIMEOUT,
        )

    def detect(self) -> list[DetectedDrive]:
        found = [self._describe(p) for p in sorted(self._block.glob("sr[0-9]*"))]
        held = set(self._held)
        for drive in found:
            if drive.device not in held and drive.device not in self._asking:
                self._asking[drive.device] = self._pool.submit(read_state, drive.device)
        return [
            DetectedDrive(
                drive.device,
                drive.vendor,
                drive.model,
                drive.revision,
                drive.serial,
                drive.port,
                DriveState.DISC_READY
                if drive.device in held
                else self._answer(drive.device),
            )
            for drive in found
        ]

    def _answer(self, device: str) -> DriveState:
        """A drive that is slow to answer must not hold up the others."""
        try:
            state = self._asking[device].result(timeout=_STATE_TIMEOUT)
        except FutureTimeout:
            return DriveState.READING
        del self._asking[device]
        return state

    def _describe(self, block: Path) -> DetectedDrive:
        hardware = Path(os.path.realpath(block / "device"))
        serial = None
        # The nearest folder with idVendor is the USB device itself. Going any
        # higher would find the serial number of the hub it is plugged into.
        for folder in hardware.parents:
            if (folder / "idVendor").exists():
                serial = _read(folder / "serial") or None
                break
        else:
            serial = self._serial_page(hardware / "vpd_pg80")
        parts = [p for p in hardware.parts if not _CHANGING_PARTS.fullmatch(p)]
        start = parts.index("devices") + 1 if "devices" in parts else 0
        return DetectedDrive(
            device=str(self._devices / block.name),
            vendor=_read(hardware / "vendor"),
            model=_read(hardware / "model"),
            revision=_read(hardware / "rev"),
            serial=serial,
            port="/".join(parts[start:]),
            state=DriveState.NO_DISC,
        )

    @staticmethod
    def _serial_page(path: Path) -> str | None:
        """Read a SATA drive's serial number, which follows a 4-byte header."""
        try:
            text = path.read_bytes()[4:].decode("ascii", "ignore")
        except OSError:
            return None
        return text.strip("\0 ") or None
