import asyncio
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from gwhipper.database import MIGRATIONS, Database, DatabaseTooNew
from gwhipper.drives import detector as detector_module
from gwhipper.drives.detector import LinuxDetector
from gwhipper.drives.model import (
    DetectedDrive,
    DriveSettings,
    DriveState,
    DriveType,
    identify,
)
from gwhipper.drives.monitor import DriveMonitor
from gwhipper.drives.simulated import SimulatedDetector
from gwhipper.drives.store import DriveStore

linux_only = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows can't hold a copy of Linux's /sys"
)


def drive(**changes) -> DetectedDrive:
    base = DetectedDrive(
        "/dev/sr0", "V", "M", "1", "S1", "usb1/1-1", DriveState.NO_DISC
    )
    return replace(base, **changes)


# --- Recognizing drives


def test_a_drive_keeps_its_id_on_another_port_and_device():
    first = identify([drive()], [])
    moved = identify([drive(port="usb1/1-2", device="/dev/sr5")], [])
    assert first.keys() == moved.keys()


def test_identical_models_are_separate():
    assert len(identify([drive(), drive(serial="S2", port="usb1/1-2")], [])) == 2


def test_without_a_serial_number_the_port_identifies_the_drive():
    a = identify([drive(serial=None)], [])
    same = identify([drive(serial=None, device="/dev/sr3")], [])
    other = identify([drive(serial=None, port="usb1/1-2")], [])
    assert a.keys() == same.keys() != other.keys()


def test_drives_sharing_a_serial_number_both_appear():
    both = identify([drive(), drive(port="usb1/1-2", device="/dev/sr1")], [])
    assert {d.port for d in both.values()} == {"usb1/1-1", "usb1/1-2"}


@pytest.fixture
def world():
    database = Database(":memory:")
    simulated = SimulatedDetector(count=3)
    store = DriveStore(database)
    yield simulated, store, DriveMonitor(simulated, store)
    database.close()


class Fixed:
    def __init__(self, *drives):
        self.drives = list(drives)

    def detect(self):
        return self.drives


def test_a_saved_drive_keeps_its_settings_when_a_twin_arrives(world):
    _, store, _ = world
    original, twin = drive(), drive(port="usb1/1-2", device="/dev/sr1")
    found = Fixed(original)
    monitor = DriveMonitor(found, store)
    asyncio.run(monitor.refresh())
    store.save(monitor.drives[0], DriveSettings(name="Top", read_offset=6))
    found.drives = [twin, original]
    asyncio.run(monitor.refresh())
    assert [(d.port, d.settings.name) for d in monitor.drives] == [
        ("usb1/1-1", "Top"),
        ("usb1/1-2", ""),
    ]


def test_a_moved_drive_keeps_its_settings_when_a_twin_arrives(world):
    _, store, _ = world
    found = Fixed(drive())
    monitor = DriveMonitor(found, store)
    asyncio.run(monitor.refresh())
    store.save(monitor.drives[0], DriveSettings(name="Top"))
    moved = drive(port="usb1/1-9")
    found.drives = [moved]
    asyncio.run(monitor.refresh())
    found.drives = [moved, drive(port="usb1/1-2", device="/dev/sr1")]
    asyncio.run(monitor.refresh())
    assert [(d.port, d.settings.name) for d in monitor.drives] == [
        ("usb1/1-9", "Top"),
        ("usb1/1-2", ""),
    ]


# --- Reading Linux's hardware list


def add_drive(sys_dir: Path, name: str, path: str, *, usb: str = "", **files) -> None:
    hardware = sys_dir / "devices" / path
    hardware.mkdir(parents=True)
    for file, text in {
        "vendor": "HL-DT-ST",
        "model": "BD-RE X  ",
        "rev": "1.02",
    }.items():
        (hardware / file).write_text(text + "\n")
    if usb:
        folder = sys_dir / "devices" / usb
        for file, text in files.items():
            (folder / file).write_text(text + "\n")
    block = sys_dir / "class" / "block" / name
    block.mkdir(parents=True)
    (block / "device").symlink_to(hardware)


@linux_only
def test_usb_drive_details(tmp_path, monkeypatch):
    monkeypatch.setattr(
        detector_module, "read_state", lambda device: DriveState.DISC_READY
    )
    add_drive(
        tmp_path,
        "sr0",
        "pci0000:00/usb1/1-3/1-3.1/1-3.1:1.0/host7/target7:0:0/7:0:0:0",
        usb="pci0000:00/usb1/1-3/1-3.1",
        idVendor="0e8d",
        serial="ABC123",
    )
    assert LinuxDetector(tmp_path, Path("/dev")).detect() == [
        DetectedDrive(
            "/dev/sr0",
            "HL-DT-ST",
            "BD-RE X",
            "1.02",
            "ABC123",
            "pci0000:00/usb1/1-3/1-3.1/1-3.1:1.0",
            DriveState.DISC_READY,
        )
    ]


@linux_only
def test_a_hubs_serial_number_is_not_the_drives(tmp_path, monkeypatch):
    monkeypatch.setattr(detector_module, "read_state", lambda d: DriveState.NO_DISC)
    add_drive(
        tmp_path,
        "sr0",
        "usb1/1-3/1-3.1/1-3.1:1.0/host7/target7:0:0/7:0:0:0",
        usb="usb1/1-3/1-3.1",
        idVendor="0e8d",
    )
    hub = tmp_path / "devices/usb1/1-3"
    (hub / "idVendor").write_text("1234\n")
    (hub / "serial").write_text("HUB\n")
    assert LinuxDetector(tmp_path, Path("/dev")).detect()[0].serial is None


@linux_only
def test_sata_serial_number(tmp_path, monkeypatch):
    monkeypatch.setattr(detector_module, "read_state", lambda d: DriveState.NO_DISC)
    path = "pci0000:00/ata3/host2/target2:0:0/2:0:0:0"
    add_drive(tmp_path, "sr0", path)
    (tmp_path / "devices" / path / "vpd_pg80").write_bytes(b"\x05\x80\x00\x06 SATA1")
    found = LinuxDetector(tmp_path, Path("/dev")).detect()[0]
    assert (found.serial, found.port) == ("SATA1", "pci0000:00/ata3")


@linux_only
def test_a_drive_that_may_not_be_opened_says_so(tmp_path):
    add_drive(tmp_path, "sr0", "ata1/host0/target0:0:0/0:0:0:0")
    found = LinuxDetector(tmp_path, tmp_path / "no-devices-here").detect()
    assert found[0].state is DriveState.CANT_OPEN


@linux_only
def test_a_stuck_drive_does_not_hold_up_the_others(tmp_path, monkeypatch):
    import threading

    release = threading.Event()
    calls = []

    def ask(device):
        calls.append(device)
        if device.endswith("sr0"):
            release.wait(10)
        return DriveState.DISC_READY

    monkeypatch.setattr(detector_module, "read_state", ask)
    monkeypatch.setattr(detector_module, "_STATE_TIMEOUT", 0.05)
    for n in range(2):
        add_drive(tmp_path, f"sr{n}", f"ata{n}/host{n}/target{n}:0:0/{n}:0:0:0")
    detector = LinuxDetector(tmp_path, Path("/dev"))
    states = [d.state for d in detector.detect()]
    detector.detect()
    release.set()
    assert states == [DriveState.READING, DriveState.DISC_READY]
    assert calls.count("/dev/sr0") == 1  # it isn't asked again while it is stuck


# --- Database


def test_refuses_a_newer_database_without_changing_it(tmp_path):
    path = tmp_path / "gwhipper.db"
    database = Database(path)
    with database.change() as db:
        db.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")
    database.close()
    before = path.read_bytes()
    with pytest.raises(DatabaseTooNew):
        Database(path)
    assert path.read_bytes() == before


def test_opening_again_keeps_the_data(tmp_path):
    path = tmp_path / "gwhipper.db"
    database = Database(path)
    with database.change() as db:
        db.execute("INSERT INTO settings VALUES ('a', 'b')")
    database.close()
    database = Database(path)
    assert database.rows("SELECT value FROM settings")[0]["value"] == "b"
    database.close()


# --- Live picture


def test_a_new_drive_needs_setup_and_a_saved_one_does_not(world):
    _, store, monitor = world
    asyncio.run(monitor.refresh())
    assert [d.needs_setup for d in monitor.drives] == [True, True, True]
    store.save(
        monitor.drives[0],
        DriveSettings("Top", "Rack 2", DriveType.EXTERNAL_SLIM, read_offset=0),
    )
    asyncio.run(monitor.refresh())
    assert not monitor.drives[0].needs_setup  # an offset of 0 is a real offset
    assert monitor.drives[0].settings.location == "Rack 2"


def test_saved_drives_come_first_and_keep_their_places(world):
    _, store, _ = world
    found = Fixed(
        drive(serial="C", port="usb1/1-10"),
        drive(serial="A", port="usb1/1-2"),
        drive(serial="B", port="usb1/1-9"),
    )
    monitor = DriveMonitor(found, store)

    def order():
        asyncio.run(monitor.refresh())
        return "".join(d.serial or "" for d in monitor.drives)

    def save(serial, name):
        chosen = next(d for d in monitor.drives if d.serial == serial)
        store.save(chosen, DriveSettings(name=name))

    assert order() == "ABC"  # untouched drives, by port
    save("C", "First")
    assert order() == "CAB"
    save("B", "Second")
    assert order() == "CBA"  # after the ones that are already set up
    save("C", "Renamed")
    assert order() == "CBA"
    found.drives = [d for d in found.drives if d.serial != "C"]
    assert order() == "CBA"  # its place is kept while it's away


def test_only_saved_drives_stay_when_unplugged(world):
    simulated, store, monitor = world
    asyncio.run(monitor.refresh())
    store.save(monitor.drives[0], DriveSettings(name="Top", read_offset=6))
    simulated.unplug("SIM0000")
    simulated.unplug("SIM0001")
    asyncio.run(monitor.refresh())
    assert [(d.serial, d.state) for d in monitor.drives] == [
        ("SIM0000", DriveState.NOT_CONNECTED),
        ("SIM0002", DriveState.NO_DISC),
    ]
    simulated.plug_in("SIM0000")
    asyncio.run(monitor.refresh())
    assert monitor.drives[0].state is DriveState.NO_DISC
    assert monitor.drives[0].settings.name == "Top"


def test_listeners_hear_about_changes_only(world):
    simulated, _, monitor = world

    async def scenario():
        await monitor.refresh()
        seen = monitor.version
        await monitor.refresh()
        assert monitor.version == seen
        assert not await monitor.wait_for_change(seen, timeout=0.05)
        waiting = asyncio.create_task(monitor.wait_for_change(seen, timeout=5))
        await asyncio.sleep(0)
        simulated.set_state("SIM0001", DriveState.DISC_READY)
        await monitor.refresh()
        assert await waiting

    asyncio.run(scenario())
