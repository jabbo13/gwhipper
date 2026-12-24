"""Whole rips, using the pretend whipper."""

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from gwhipper.api.app import create_app
from gwhipper.config import Config
from gwhipper.database import Database
from gwhipper.rips import folders as folders_module
from gwhipper.rips import manager as manager_module
from gwhipper.rips.model import RipState, TrackState
from gwhipper.whipper.output import Progress


def test_one_press_rips_a_known_disc(box, told):
    disc = box.insert("one_match")
    assert disc["lookup"] == "found" and len(disc["releases"]) == 1
    assert box.rip() == 204
    rip = box.state("finished")
    assert {t["state"] for t in rip["tracks"]} == {"accurate"}
    assert box.files("finished") == ["Ida Vance/Paper Moons (2004)"]
    assert not list((box.folder / "output" / "working").iterdir())
    assert told == ["Rip started", "Rip finished"]
    # The disc is ejected, but the card keeps the result until the next disc.
    box.until(lambda: box.drive()["state"] == "tray_open")
    assert box.drive()["rip"]["id"] == rip["id"]
    box.insert("one_match")
    assert box.drive()["rip"] is None


def test_choosing_between_releases(box, told):
    disc = box.insert("several")
    assert len(disc["releases"]) == 3 and told == ["Which release?"]
    assert (box.rip(), box.reason) == (409, "choose_release")
    assert box.rip(release_id="made up") == 409
    assert box.rip(release_id=disc["releases"][1]["id"]) == 204
    states = [t["state"] for t in box.state("finished")["tracks"]]
    assert states.count("no_match") == 1 and states.count("not_in_database") == 1


def test_unreachable_discs(box, told):
    assert box.insert("offline")["lookup"] == "offline"
    assert box.post(f"drives/{box.drive()['id']}/look-up") == 200
    box.until(lambda: box.drive()["disc"]["lookup"] == "found")


def test_a_cdr_is_only_ripped_when_allowed(box, told):
    box.insert("cdr")
    assert box.rip() == 204
    box.until(lambda: box.drive()["disc"]["is_cdr"] and not box.drive()["rip"])
    assert box.failed == [] and told == ["This is a CD-R"]
    assert box.rip(allow_cdr=True) == 204
    box.state("finished")
    settings = {"cdr_without_asking": True}
    assert box.client.put("/api/settings/ripping", json=settings).status_code == 204
    box.insert("cdr")
    assert box.rip(already_have=True) == 204
    box.state("finished")


@pytest.mark.parametrize("allowed", [False, True])
def test_a_title_cant_pose_as_a_cdr(box, told, monkeypatch, allowed):
    """Whatever the messages say, a rip that worked is kept."""
    usual = Progress._line

    def fooled(self, stream, line):
        usual(self, stream, line)
        self.is_cdr = True

    monkeypatch.setattr(Progress, "_line", fooled)
    box.insert("one_match")
    assert box.rip(allow_cdr=allowed) == 204
    box.state("finished")
    assert box.files("finished") == ["Ida Vance/Paper Moons (2004)"]
    assert told == ["Rip started", "Rip finished"]


def test_a_failed_rip_has_its_files_at_once(box, monkeypatch):
    """Even if what comes after a rip takes a while."""
    manager = box.app.state.manager
    usual = manager._check_library_again

    async def slow():
        await asyncio.sleep(1)
        await usual()

    monkeypatch.setattr(manager, "_check_library_again", slow)
    box.insert("scratched")
    box.rip(options={"max_retries": 1})
    assert box.state("failed")["has_files"]


def test_an_unreadable_track_stops_the_rip(box, told):
    box.insert("scratched")
    options = {"max_retries": 2}
    assert box.rip(options=options) == 204
    rip = box.state("failed")
    assert rip["reason"] == "tracks_unreadable" and rip["has_files"]
    states = [t["state"] for t in rip["tracks"]]
    assert states == ["ripped"] * 3 + ["failed"] + ["waiting"] * 5
    assert box.files("failed") == ["Oren Vale/Glasshouse (2004)"]
    assert not list((box.folder / "output" / "failed").rglob("*.part"))
    assert told[-1] == "Rip failed"
    assert box.drive()["state"] == "disc_ready"  # a failed disc stays in
    # A failed retry keeps both copies.
    assert box.post(f"rips/{rip['id']}/retry", {"options": options}) == 204
    box.until(lambda: len(box.failed) == 2)
    assert len(box.files("failed")) == 2


def test_keep_going_still_counts_as_failed(box):
    box.insert("scratched")
    assert box.rip(options={"max_retries": 1, "keep_going": True}) == 204
    rip = box.state("failed")
    states = [t["state"] for t in rip["tracks"]]
    assert states.count("failed") == 1 and states.count("accurate") == 8
    assert box.post(f"rips/{rip['id']}/keep") == 204
    assert box.files("failed") == []
    assert box.files("finished") == ["Oren Vale/Glasshouse (2004)"]
    assert box.failed == [] and box.drive()["rip"] is None
    assert (box.post(f"rips/{rip['id']}/keep"), box.reason) == (409, "already_done")


def test_a_successful_retry_deletes_the_failed_copy(box, monkeypatch):
    box.insert("scratched")
    box.rip(options={"max_retries": 1})
    rip = box.state("failed")
    disc = box.app.state.monitor._detector._discs["/dev/sr0"]
    clean = type(disc)("one_match", disc.toc, disc.releases)
    box.app.state.monitor._detector._discs["/dev/sr0"] = clean
    assert box.post(f"rips/{rip['id']}/retry") == 204
    box.state("finished")
    box.until(lambda: box.failed == [])
    assert box.files("failed") == [] and len(box.files("finished")) == 1


def test_deleting_a_failed_rip(box):
    box.insert("scratched")
    box.rip(options={"max_retries": 1})
    rip = box.state("failed")
    assert box.client.delete(f"/api/rips/{rip['id']}").status_code == 204
    assert box.files("failed") == [] and box.drive()["rip"] is None
    assert box.drive()["disc"]["lookup"] == "found"


def test_a_failed_rip_leaves_the_card_when_another_disc_goes_in(box):
    box.insert("scratched")
    box.rip(options={"max_retries": 1})
    failed = box.state("failed")
    box.post("simulation/SIM0000/open")
    box.until(lambda: box.drive()["state"] == "tray_open" and not box.drive()["disc"])
    assert box.drive()["rip"]["disc_in"] is None
    assert (box.post(f"rips/{failed['id']}/retry"), box.reason) == (409, "no_disc")
    box.insert("scratched")  # the same disc again
    assert box.drive()["rip"]["id"] == failed["id"]
    box.post("simulation/SIM0000/open")
    box.until(lambda: box.drive()["state"] == "tray_open" and not box.drive()["disc"])
    box.insert("one_match")
    assert box.drive()["rip"] is None and [r.id for r in box.failed] == [failed["id"]]
    # It can be retried from any drive that holds the disc.
    box.set_up(1)
    box.insert("scratched", 1)
    assert (
        box.post(f"rips/{failed['id']}/retry", {"options": {"max_retries": 1}}) == 204
    )
    box.state("failed", 1)


# --- Things that go wrong


@pytest.fixture
def slow(make):
    box = make(seconds=30)
    box.set_up()
    box.insert("one_match")
    return box


def reading(box) -> dict:
    def begun():
        rip = box.drive()["rip"]
        return rip and rip["current_track"] and rip

    return box.until(begun, 40)


@pytest.fixture
def quick_toc(monkeypatch):
    """Tracks take long, but the table of contents doesn't."""
    from gwhipper.simulation import SimulatedDisc

    original = SimulatedDisc.for_whipper

    def patched(self, seconds):
        return original(self, 3)

    monkeypatch.setattr(SimulatedDisc, "for_whipper", patched)


def test_canceling_deletes_everything_ripped_so_far(quick_toc, slow, told):
    assert slow.rip() == 204
    rip = reading(slow)
    slow.until(lambda: slow.drive()["rip"]["minutes_left"])
    assert (slow.rip(), slow.reason) == (409, "already_ripping")
    path = f"/api/drives/{slow.drive()['id']}"
    assert slow.client.delete(path).status_code == 409
    assert slow.post(f"rips/{rip['id']}/cancel") == 204
    assert slow.drive()["rip"] is None and slow.failed == []
    assert slow.drive()["disc"]["lookup"] == "found"
    assert not list((slow.folder / "output" / "working").iterdir())
    assert slow.files("finished") == slow.files("failed") == []
    assert told == ["Rip started"]
    assert slow.post(f"rips/{rip['id']}/cancel") == 409


def test_whippers_output_can_be_followed(quick_toc, slow):
    slow.rip()
    address = f"/api/rips/{reading(slow)['id']}/output"
    output = slow.until(lambda: (o := slow.client.get(address).json())["now"] and o)
    assert (
        "Reading track 1 of" in output["now"] or "Verifying track 1 of" in output["now"]
    )
    assert any("ripping track 1 of" in line for line in output["lines"])
    assert slow.client.get("/api/rips/999/output").status_code == 404


def test_whippers_output_after_a_rip(box):
    box.set_up()
    box.insert("one_match")
    box.rip()
    rip = box.state("finished")
    output = box.client.get(f"/api/rips/{rip['id']}/output").json()
    assert output["lines"] and output["now"] == ""
    assert len(rip["messages"]) <= 60


def test_unplugging_a_drive_interrupts_its_rip(quick_toc, slow, told):
    slow.rip()
    reading(slow)
    slow.post("simulation/SIM0000/unplug")
    rip = slow.state("interrupted")
    assert rip["reason"] == "unplugged" and told[-1] == "Rip interrupted"
    assert slow.drive()["state"] == "not_connected"
    assert "ripping" not in {t["state"] for t in rip["tracks"]}


def test_stopping_gwhipper_interrupts_rips(quick_toc, slow, make, told):
    slow.rip()
    slow.until(
        lambda: (r := slow.drive()["rip"]) and r["tracks"][0]["state"] == "ripped", 30
    )
    slow.close()
    slow.close = lambda: None
    again = make()
    (rip,) = again.failed
    assert (rip.state, rip.reason) == (RipState.INTERRUPTED, "restarted")
    assert rip.tracks[0].state is TrackState.RIPPED and rip.folder
    assert again.files("failed") == ["Ida Vance/Paper Moons (2004)"]
    assert not list((again.folder / "output" / "working").iterdir())
    assert again.drive()["rip"]["state"] == "interrupted"
    assert told[-1] == "Rip interrupted"


def test_two_drives_rip_at_once(box):
    box.set_up(1)
    box.insert("one_match", 0)
    box.insert("one_match", 1)
    assert box.rip(0) == box.rip(1) == 204
    box.state("finished", 0)
    box.state("finished", 1)
    assert len(box.files("finished")) == 2


def test_the_same_album_twice_keeps_both(box):
    box.set_up(1)
    for n in (0, 1):
        box.insert("several", n)
        release = box.drive(n)["disc"]["releases"][0]["id"]
        assert box.rip(n, release_id=release, already_have=n == 1) == 204
        box.state("finished", n)
    names = ["Tomas Reyes Quartet/Night Ferry (2004)"]
    assert box.files("finished") == [names[0], f"{names[0]} (2)"]


def test_a_finished_rip_that_cant_be_moved_is_not_lost(box, monkeypatch):
    move = folders_module.Folders._move

    def refuse(self, *_):
        raise PermissionError("read-only")

    monkeypatch.setattr(folders_module.Folders, "_move", refuse)
    box.insert("one_match")
    box.rip()
    rip = box.state("failed")
    assert rip["reason"] == "cant_move"
    rip = box.until(lambda: (r := box.drive()["rip"]) and r["has_files"] and r)
    assert (box.post(f"rips/{rip['id']}/keep"), box.reason) == (409, "cant_move")
    monkeypatch.setattr(folders_module.Folders, "_move", move)
    assert box.post(f"rips/{rip['id']}/keep") == 204
    assert len(box.files("finished")) == 1


def test_reasons_why_a_rip_cant_start(box, monkeypatch):
    assert (box.rip(), box.reason) == (409, "no_disc")
    box.insert("one_match", 1)
    assert (box.rip(1), box.reason) == (409, "needs_setup")
    monkeypatch.setattr(folders_module, "SPACE_NEEDED", 10**18)
    box.insert("one_match")
    assert (box.rip(), box.reason) == (409, "folder_full")
    assert box.drive()["rip"] is None


def test_whipper_missing(box, monkeypatch):
    missing = manager_module.Whipper(("no-such-program",))
    monkeypatch.setattr(box.app.state.manager, "_whipper", missing)
    box.insert("one_match")
    assert box.rip() == 204
    rip = box.state("failed")
    assert rip["reason"] == "whipper" and not rip["has_files"]
    assert "couldn't be started" in rip["messages"][-1]
    assert (box.post(f"rips/{rip['id']}/keep"), box.reason) == (409, "no_files")


def test_an_old_lookup_is_dropped_when_the_disc_changes(box, monkeypatch):
    import asyncio

    service = box.app.state.manager._musicbrainz
    original = type(service).look_up

    async def slow_at_first(self, disc_id):
        found = await original(self, disc_id)
        if found and found[0].title == "Paper Moons":
            await asyncio.sleep(0.5)
        return found

    monkeypatch.setattr(type(service), "look_up", slow_at_first)
    box.post("simulation/SIM0000/one_match")
    box.until(lambda: box.drive()["disc"])
    box.post("simulation/SIM0000/open")
    box.until(lambda: not box.drive()["disc"])
    assert box.insert("one_match")["releases"][0]["title"] == "Harbour Lights"
    time.sleep(0.6)
    assert box.drive()["disc"]["releases"][0]["title"] == "Harbour Lights"


def test_an_unreadable_disc(box, monkeypatch):
    def broken(_):
        raise OSError("scratched")

    monkeypatch.setattr(box.app.state.monitor._detector, "read_toc", broken)
    assert box.insert("one_match")["lookup"] == "unreadable"
    assert box.rip(details={"album": "A", "artist": "B"}) == 409


def test_ejecting(box):
    for choice, state in (("never", "disc_ready"), ("success", "tray_open")):
        box.insert("one_match")
        box.rip(options={"eject": choice})
        box.state("finished")
        time.sleep(0.2)
        assert box.drive()["state"] == state
        if choice == "never":
            rip = box.drive()["rip"]
            assert box.post(f"rips/{rip['id']}/clear") == 204
            assert box.drive()["rip"] is None and box.drive()["disc"]
            box.post("simulation/SIM0000/open")
            box.until(lambda: not box.drive()["disc"])


def test_order_of_drives(box):
    box.set_up(1)
    ids = [box.drive(1)["id"], box.drive(0)["id"]]
    assert box.client.put("/api/drive-order", json={"drives": ids}).status_code == 204
    assert [d["serial"] for d in box.get("drives")] == ["SIM0001", "SIM0000", "SIM0002"]


def test_covers(box):
    release = box.insert("one_match")["releases"][0]["id"]
    reply = box.client.get(f"/api/covers/{release}")
    assert reply.headers["content-type"] == "image/svg+xml"
    assert "private" in reply.headers["cache-control"]
    assert box.client.get("/api/covers/nope").status_code == 404
    # One without its own cover can use the one of its release group.
    (bare,) = [
        r
        for r in box.insert("several")["releases"]
        if box.client.get(f"/api/covers/{r['id']}").status_code == 404
    ]
    borrowed = f"/api/covers/{bare['id']}/group/{bare['group']}"
    assert box.client.get(borrowed).headers["content-type"] == "image/svg+xml"
    assert box.client.get(f"/api/covers/{release}/group/{release}").status_code == 404


def test_two_people_pressing_rip_at_once_start_one_rip(box):
    box.insert("one_match")
    address = f"/api/drives/{box.drive()['id']}/rip"
    with ThreadPoolExecutor(5) as people:
        presses = [people.submit(box.client.post, address, json={}) for _ in range(5)]
    codes = sorted(press.result().status_code for press in presses)
    assert codes == [204, 409, 409, 409, 409]
    box.state("finished")
    assert len(box.files("finished")) == 1


def test_marking_a_kept_rip_as_incomplete_is_a_choice(box):
    settings = {"mark_incomplete": True}
    assert box.client.put("/api/settings/ripping", json=settings).status_code == 204
    box.insert("scratched")
    box.rip(options={"max_retries": 1})
    assert box.post(f"rips/{box.state('failed')['id']}/keep") == 204
    assert box.files("finished") == ["Oren Vale/Glasshouse (2004) (incomplete)"]


def test_every_disc_that_waits_for_someone_sends_one_alert(box, told, monkeypatch):
    def swap(kind, words):
        box.post("simulation/SIM0000/open")
        box.until(lambda: box.drive()["state"] == "tray_open")
        told.clear()
        box.post(f"simulation/SIM0000/{kind}")
        box.until(lambda: told)
        time.sleep(0.3)  # several more looks at the drive
        assert told == [words]

    swap("insert-data", "Not an audio CD")
    swap("several", "Which release?")
    swap("unknown", "No release matches")
    swap("offline", "Can't look up disc")

    def broken(_):
        raise OSError("scratched")

    monkeypatch.setattr(box.app.state.monitor._detector, "read_toc", broken)
    swap("one_match", "Can't read disc")


def test_the_number_of_columns(box):
    assert box.get("settings")["dashboard"] == {"columns": None}
    for columns, code in ((3, 204), (0, 422), (7, 422), (None, 204)):
        reply = box.client.put("/api/settings/dashboard", json={"columns": columns})
        assert reply.status_code == code


def test_listening_to_ripped_tracks(box):
    def listen(rip_id, number, **headers):
        return box.client.get(f"/api/rips/{rip_id}/tracks/{number}", headers=headers)

    box.insert("one_match")
    box.rip()
    rip = box.state("finished")["id"]
    whole = listen(rip, 1)
    assert whole.status_code == 200 and whole.content.startswith(b"fLaC")
    assert whole.headers["content-type"] == "audio/flac"
    # Browsers ask for parts, to skip ahead.
    part = listen(rip, 1, range="bytes=0-3")
    assert (part.status_code, part.content) == (206, b"fLaC")
    assert listen(rip, 50).status_code == 404
    assert listen(rip, -1).status_code == 422
    assert listen(rip + 1, 1).status_code == 404
    # Moved outside gwhipper.
    album = next((box.folder / "output" / "finished" / "Ida Vance").iterdir())
    album.rename(album.with_name("Moved"))
    assert listen(rip, 1).status_code == 404

    box.insert("scratched")
    box.rip(options={"max_retries": 1})
    failed = box.state("failed")["id"]
    codes = [listen(failed, n).status_code for n in (1, 3, 4, 5)]
    assert codes == [200, 200, 404, 404]
    assert box.post(f"rips/{failed}/keep") == 204
    # It is no longer on its card, but the history can still play it.
    assert listen(failed, 1).status_code == 200
    assert box.client.delete(f"/api/history/{failed}").status_code == 204
    assert listen(failed, 1).status_code == 404


@pytest.mark.parametrize("busy_times", [2, 10_000])
def test_a_busy_file_does_not_turn_a_canceled_rip_into_a_failed_one(
    quick_toc, slow, told, monkeypatch, busy_times
):
    """Antivirus programs, for example, briefly open new files."""
    delete, asked = folders_module.shutil.rmtree, []

    def busy(path, *args, **kwargs):
        asked.append(path)
        if len(asked) <= busy_times:
            raise PermissionError("in use")
        delete(path, *args, **kwargs)

    slow.rip()
    rip = reading(slow)
    monkeypatch.setattr(folders_module.shutil, "rmtree", busy)
    assert slow.post(f"rips/{rip['id']}/cancel") == 204
    assert slow.drive()["rip"] is None and slow.failed == []
    assert told == ["Rip started"]
    left = list((slow.folder / "output" / "working").iterdir())
    assert bool(left) == (busy_times > 2)
    # What couldn't be deleted goes at the next start.
    monkeypatch.setattr(folders_module.shutil, "rmtree", delete)
    slow.client.portal.call(slow.app.state.manager.recover)
    assert not list((slow.folder / "output" / "working").iterdir())


def test_a_busy_file_does_not_make_a_finished_rip_fail(box, monkeypatch):
    def busy(*_, **__):
        raise PermissionError("in use")

    monkeypatch.setattr(folders_module.shutil, "rmtree", busy)
    box.insert("one_match")
    box.rip()
    box.state("finished")
    assert len(box.files("finished")) == 1


# --- The music library


def own(box, *folders):
    for folder in folders:
        (box.folder / "output" / "finished" / folder).mkdir(parents=True)
    box.app.state.manager._library = None  # as if gwhipper had just started


HAVE = "You may already have this"


def test_an_album_from_before_gwhipper(box, told):
    own(box, "ida vance - paper moons [FLAC]")
    disc = box.insert("one_match")
    (release,) = disc["releases"]
    assert disc["already_have"] == {release["id"]: "ida vance - paper moons [FLAC]"}
    assert told == [HAVE]
    assert (box.rip(), box.reason) == (409, "already_have")
    assert box.rip(already_have=True) == 204
    box.state("finished")
    assert box.files("finished") == ["Ida Vance/Paper Moons (2004)"]


def test_a_disc_that_was_ripped_before(box, told):
    def again():
        box.post("simulation/SIM0000/open")
        box.until(lambda: not box.drive()["disc"])
        told.clear()
        return box.insert("scratched")

    assert box.insert("scratched")["already_have"] == {}
    box.rip(options={"max_retries": 1})
    failed = box.state("failed")["id"]
    assert box.post(f"rips/{failed}/keep") == 204
    # The disc is still in, and the library now has it. Nobody needs an alert.
    box.until(lambda: box.drive()["disc"]["already_have"])
    assert HAVE not in told
    folder = box.folder / "output" / "finished" / "Oren Vale" / "Glasshouse (2004)"
    assert list(again()["already_have"].values()) == ["Oren Vale/Glasshouse (2004)"]
    assert told == [HAVE]
    folder.rename(folder.with_name("Something else"))
    assert again()["already_have"] == {} and told == []


def test_choosing_comes_before_the_warning(box, told):
    own(box, "Tomas Reyes Quartet/Night Ferry")
    disc = box.insert("several")
    assert len(disc["already_have"]) == 3 and told == ["Which release?"]
    release = {"release_id": disc["releases"][2]["id"]}
    assert (box.rip(**release), box.reason) == (409, "already_have")
    assert box.rip(**release, already_have=True) == 204


def test_retrying_does_not_warn_again(box):
    own(box, "Oren Vale/Glasshouse")
    box.insert("scratched")
    box.rip(options={"max_retries": 1}, already_have=True)
    rip = box.state("failed")["id"]
    assert box.post(f"rips/{rip}/retry", {"options": {"max_retries": 1}}) == 204


def test_a_slow_library_does_not_hold_up_a_rip(box, told, monkeypatch):
    read, ready = manager_module.read_library, threading.Event()

    def slow(top):
        ready.wait(10)
        return read(top)

    own(box, "Ida Vance/Paper Moons")
    monkeypatch.setattr(manager_module, "read_library", slow)
    disc = box.insert("one_match")
    assert disc["checking_library"] and disc["already_have"] == {}
    ready.set()
    box.until(lambda: box.drive()["disc"]["already_have"])
    assert not box.drive()["disc"]["checking_library"] and told == [HAVE]

    ready.clear()
    box.app.state.manager._library = None
    box.post("simulation/SIM0000/open")
    box.until(lambda: not box.drive()["disc"])
    told.clear()
    assert box.insert("one_match")["checking_library"]
    assert box.rip() == 204
    ready.set()
    assert box.state("finished")
    assert HAVE not in told


def test_a_library_that_cant_be_read_only_costs_the_warning(box, told, monkeypatch):
    def broken(_):
        raise PermissionError("no")

    own(box, "Ida Vance/Paper Moons")
    monkeypatch.setattr(manager_module, "read_library", broken)
    assert box.insert("one_match")["already_have"] == {} and told == []
    assert box.rip() == 204


def test_a_library_that_fails_later_only_costs_the_warning(box, told, monkeypatch):
    def broken(*_):
        raise OSError("the disk is gone")

    own(box, "Ida Vance/Paper Moons")
    monkeypatch.setattr(manager_module.LibraryIndex, "find", broken)
    disc = box.insert("one_match")
    assert len(disc["releases"]) == 1 and disc["already_have"] == {}
    assert box.rip() == 204


def test_choosing_names(box):
    def save(**changes):
        reply = box.client.put("/api/settings/naming", json=changes)
        return reply.status_code

    assert box.get("settings")["naming"]["arrangement"] == "artist_album_year"
    assert save(arrangement="custom", folder="%A") == 422
    assert save(arrangement="nope") == 422
    pattern = {"folder": "%A - %D", "files": "%n %t"}
    assert save(arrangement="custom", **pattern) == 204
    box.insert("one_match")
    box.rip()
    rip = box.state("finished")
    assert box.files("finished")[0] == "Ida Vance - Paper Moons/First Boat Out 06.flac"
    # Playing still finds the right file, whatever it's called.
    found = box.client.get(f"/api/rips/{rip['id']}/tracks/2")
    assert found.status_code == 200

    def preview(**changes):
        return box.client.post("/api/names/preview", json=changes).json()

    good = preview(arrangement="artist_album")
    assert good["problem"] is None
    assert good["examples"]["album"] == "Ida Vance/Paper Moons/01. First Light.flac"
    bad = preview(arrangement="custom", files="%n")
    assert bad["problem"] == {"field": "files", "problem": "needs_track"}


def test_demo_mode_never_uses_the_real_library(tmp_path):
    config = Config(simulated_drives=1, library_dir=tmp_path / "music")
    app = create_app(config, Database(tmp_path / "gwhipper.db"))
    assert app.state.folders.library != tmp_path / "music"


def test_rips_from_before_names_were_saved(box):
    box.insert("scratched")
    box.rip(options={"max_retries": 1})
    rip = box.state("failed")["id"]
    root = box.folder / "output" / "failed"
    (root / "album").mkdir()
    (root / "Oren Vale" / "Glasshouse (2004)").rename(root / "album" / "Old name")
    with box.database.change() as db:
        db.execute("UPDATE rips SET names = NULL, folder = 'album/Old name'")
    box.client.portal.call(box.app.state.manager._reload)
    assert box.post(f"rips/{rip}/keep") == 204
    assert box.files("finished") == ["album/Old name"]


def test_ejecting_a_disc_that_nobody_wants_to_rip(box, monkeypatch):
    eject = f"drives/{box.drive()['id']}/eject"
    assert box.post(eject) == 409 and box.reason == "no_disc"
    # It needs no setup, and works for any kind of disc.
    for kind in ("several", "insert-data"):
        box.post(f"simulation/SIM0000/{kind}")
        box.until(lambda: box.drive()["state"] in ("disc_ready", "not_audio"))
        assert box.post(eject) == 204
        box.until(lambda: box.drive()["state"] == "tray_open")

    def stuck(_):
        raise OSError("it won't open")

    box.post("simulation/SIM0000/insert-data")
    box.until(lambda: box.drive()["state"] == "not_audio")
    monkeypatch.setattr(box.app.state.monitor._detector, "eject", stuck)
    assert box.post(eject) == 409 and box.reason == "cant_eject"


def test_a_rip_keeps_its_disc(quick_toc, slow):
    slow.rip()
    reading(slow)
    assert slow.post(f"drives/{slow.drive()['id']}/eject") == 409
    assert slow.reason == "already_ripping"
    assert slow.drive()["state"] != "tray_open"


def analyze(box) -> None:
    """Run a whole analysis with the disc that is in."""
    number = box.client.post(f"/api/drives/{box.drive()['id']}/analysis").json()

    def ended():
        now = box.drive()["analysis"]
        return now["number"] == number["number"] and now["state"] != "running"

    box.until(ended)


def test_analyzing_a_drive(box, told):
    address = f"drives/{box.drive()['id']}/analysis"
    assert box.drive()["defeats_cache"] is None
    assert box.post(address) == 409 and box.reason == "no_disc"
    # The pretend whipper finds something else with each of these.
    for kind, answer in (("one_match", True), ("several", False)):
        box.insert(kind)
        analyze(box)
        assert box.drive()["analysis"]["state"] == "done"
        assert box.drive()["defeats_cache"] is answer
    # A failed one keeps what was known, and tells someone.
    box.insert("scratched")
    analyze(box)
    assert box.drive()["analysis"]["state"] == "failed"
    assert box.drive()["defeats_cache"] is False
    assert told[-1] == "Can't analyze drive"


def test_the_log_says_what_the_analysis_found(box):
    def cache_line():
        rip = box.state("finished")
        log = box.client.get(f"/api/history/{rip['id']}").json()["log"]
        return next(line.strip() for line in log.splitlines() if "cache" in line)

    box.insert("one_match")
    box.rip()
    assert cache_line() == "Defeat audio cache: null"
    box.insert("one_match")
    analyze(box)
    box.rip(already_have=True)
    assert cache_line() == "Defeat audio cache: True"


def test_an_analysis_has_the_drive_to_itself(quick_toc, slow):
    drive = f"drives/{slow.drive()['id']}"
    assert slow.post(f"{drive}/analysis") == 200
    assert slow.drive()["analysis"]["state"] == "running"
    for action in ("analysis", "eject"):
        assert slow.post(f"{drive}/{action}") == 409
        assert slow.reason == "already_ripping"
    assert slow.rip() == 409
    assert slow.client.delete(f"/api/{drive}/analysis").status_code == 204
    assert slow.drive()["analysis"]["state"] == "canceled"
    assert slow.drive()["defeats_cache"] is None
    assert slow.client.delete(f"/api/{drive}/analysis").status_code == 409
    assert slow.rip() == 204  # it is free again


def test_unplugging_a_drive_stops_its_analysis(quick_toc, slow):
    assert slow.post(f"drives/{slow.drive()['id']}/analysis") == 200
    slow.post("simulation/SIM0000/unplug")
    slow.until(lambda: slow.drive()["analysis"]["state"] == "canceled")
