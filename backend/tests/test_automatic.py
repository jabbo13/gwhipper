"""Automatic ripping, and telling which release a disc is."""

import time

import pytest

from gwhipper.discs.barcode import checked, plain
from gwhipper.drives.model import DriveState
from gwhipper.metadata.model import Release
from gwhipper.metadata.musicbrainz import LookupFailed
from gwhipper.rips.choosing import Choice, ChosenBy, Doubt, Preference, choose
from gwhipper.rips.folders import Folders
from gwhipper.simulation import SimulatedDisc, SimulatedMusicBrainz
from tests.conftest import Box

US = Preference("US")
ANYWHERE = Preference("US", other_country=True)


def release(name: str, barcode: str = "", *codes: str) -> Release:
    return Release(id=name, title="T", artist="A", barcode=barcode, country_codes=codes)


A = release("a", "0 12345-67890 5", "US")
B = release("b", "012345678905", "GB")
C = release("c", "4012345678901", "DE")
D = release("d", "", "US")
E = release("e", "", "GB", "US")
F = release("f", "", "GB")
STORED = "0012345678905"


@pytest.mark.parametrize(
    ("releases", "barcode", "preference", "expected"),
    [
        # The barcode matches one release, whatever its country.
        ([A, C, D], STORED, None, Choice(A, ChosenBy.BARCODE)),
        ([B, C, D], STORED, US, Choice(B, ChosenBy.BARCODE)),
        ([B], STORED, US, Choice(B, ChosenBy.BARCODE)),
        # It matches several.
        ([A, B, D], STORED, US, Choice(A, ChosenBy.COUNTRY)),
        ([A, B], STORED, None, Choice()),
        ([A, B], STORED, Preference("FR", other_country=True), Choice()),
        # It matches none.
        ([C], STORED, ANYWHERE, Choice(doubt=Doubt.BARCODE)),
        ([C], STORED, None, Choice(doubt=Doubt.BARCODE)),
        ([C, D], STORED, US, Choice()),
        # Nothing to compare, one release.
        ([C], "", None, Choice(C, ChosenBy.ONLY_MATCH)),
        ([D], STORED, US, Choice(D, ChosenBy.ONLY_MATCH)),
        ([C], "", Preference(), Choice(C, ChosenBy.ONLY_MATCH)),
        ([C], "", US, Choice(doubt=Doubt.COUNTRY)),
        ([release("x")], "", US, Choice(doubt=Doubt.COUNTRY)),
        ([F], STORED, ANYWHERE, Choice(F, ChosenBy.ONLY_MATCH)),
        # Nothing to compare, several releases.
        ([C, D, F], "", US, Choice(D, ChosenBy.COUNTRY)),
        ([D, F], STORED, US, Choice(D, ChosenBy.COUNTRY)),
        ([D, E], "", US, Choice()),
        ([C, F], "", ANYWHERE, Choice()),
        ([C, D], "", None, Choice()),
    ],
)
def test_choosing(releases, barcode, preference, expected):
    assert choose(releases, barcode, preference, pick=True) == expected


@pytest.mark.parametrize(
    ("releases", "barcode", "preference", "expected"),
    [
        # Several match, so someone chooses. A barcode can be wrong, too.
        ([A, C, D], STORED, US, Choice()),
        ([C, D, F], "", US, Choice()),
        # Only one matches. What speaks against it still counts.
        ([A], STORED, None, Choice(A, ChosenBy.BARCODE)),
        ([D], "", None, Choice(D, ChosenBy.ONLY_MATCH)),
        ([C], STORED, None, Choice(doubt=Doubt.BARCODE)),
        ([C], "", US, Choice(doubt=Doubt.COUNTRY)),
    ],
)
def test_someone_chooses_at_first(releases, barcode, preference, expected):
    assert choose(releases, barcode, preference, pick=False) == expected


def test_only_real_barcodes_count():
    assert checked("0075678650222") and checked("4099964256666")
    for bad in ("0" * 13, "0075678650223", "75678650222", "", "00756786502 2"):
        assert checked(bad) == ""
    assert plain("0075678650222") == plain("075678650222") == "75678650222"
    assert plain("[none]") == ""


def turn_on(box: Box, **more) -> None:
    change(box, automatic=True, **more)


def change(box: Box, **more) -> None:
    ripping = box.get("settings")["ripping"] | more
    reply = box.client.put("/api/settings/ripping", json=ripping)
    assert reply.status_code == 204, reply.text


def insert(box: Box, kind: str) -> None:
    assert box.post(f"simulation/SIM0000/{kind}") == 204


def settled(box: Box) -> dict:
    """The drive, once gwhipper is done with a disc that it doesn't rip."""
    manager = box.app.state.manager

    def done():
        slot = manager.slot(box.drive()["id"])
        return slot.identifying and slot.identifying.done() and not slot.busy

    box.until(done)
    assert box.drive()["rip"] is None
    return box.drive()


def test_a_cd_is_ripped_when_it_is_put_in(box, told):
    turn_on(box)
    insert(box, "one_match")
    rip = box.state("finished")
    assert (rip["chosen_by"], rip["country"]) == ("only_match", "")
    assert told == ["Rip started", "Rip finished"]
    # The same CD again is probably already in the library.
    insert(box, "insert-again")
    disc = settled(box)["disc"]
    assert disc["suggested"] in disc["already_have"]
    assert told[-1] == "You may already have this"


def test_it_is_off_at_first(box):
    disc = box.insert("one_match")
    assert disc["suggested"] and settled(box)
    # Turning it on doesn't start a disc that is already there.
    turn_on(box)
    assert box.post(f"drives/{box.drive()['id']}/look-up") == 200
    assert settled(box)
    assert box.rip() == 204
    assert box.state("finished")["chosen_by"] is None


def test_several_match_a_cd_with_a_barcode(box, told):
    """The barcode that is stored on a CD can belong to another release."""
    assert box.get("settings")["ripping"]["pick_release"] is False
    turn_on(box, country="US")
    insert(box, "same_barcode")
    disc = settled(box)["disc"]
    assert disc["suggested"] is None and len(disc["same_barcode"]) == 1
    assert told == ["Which release?"]


def test_the_country_decides(box, told):
    turn_on(box, country="US", pick_release=True)
    insert(box, "several")
    rip = box.state("finished")
    assert (rip["chosen_by"], rip["country"]) == ("country", "US")
    assert "Which release?" not in told


def test_several_without_a_preference(box, told):
    turn_on(box, pick_release=True)
    insert(box, "several")
    assert settled(box)["disc"]["suggested"] is None
    assert told == ["Which release?"]


def test_the_only_match_is_from_another_country(box, told):
    turn_on(box, country="US")
    insert(box, "one_match")
    disc = settled(box)["disc"]
    assert (disc["doubt"], disc["suggested"]) == ("country", None)
    assert told == ["Check the release"]
    # Nothing starts by itself, but someone can choose it.
    assert (box.rip(), box.reason) == (409, "choose_release")
    turn_on(box, country="US", other_country=True)
    insert(box, "insert-again")
    assert box.state("finished")["chosen_by"] == "only_match"


def test_the_barcode_decides(box, told):
    turn_on(box, country="DE", pick_release=True)
    insert(box, "same_barcode")
    assert box.state("finished")["chosen_by"] == "barcode"
    insert(box, "other_barcode")
    disc = settled(box)["disc"]
    assert disc["doubt"] == "barcode" and disc["same_barcode"] == []
    assert told[-1] == "Check the release"


def test_the_barcode_helps_without_automatic_ripping(box, told):
    change(box, pick_release=True)
    disc = box.insert("same_barcode")
    assert len(disc["releases"]) == 3
    assert disc["same_barcode"] == [disc["suggested"]] and told == []
    assert box.rip() == 204
    assert box.state("finished")["release_id"] == disc["suggested"]
    assert box.insert("other_barcode")["doubt"] == "barcode"
    assert told[-1] == "Check the release"


def test_a_drive_that_cant_read_the_barcode(box, monkeypatch):
    def broken(self, device):
        raise OSError("not supported")

    kind = type(box.app.state.manager._detector)
    monkeypatch.setattr(kind, "read_barcode", broken)
    disc = box.insert("other_barcode")
    assert disc["doubt"] is None and disc["suggested"]


def test_discs_that_still_need_an_answer(box, told):
    turn_on(box)
    for kind, alert in (
        ("unknown", "No release matches"),
        ("offline", "Can't look up disc"),
    ):
        insert(box, kind)
        settled(box)
        assert told[-1] == alert
    insert(box, "cdr")
    box.until(lambda: "This is a CD-R" in told)
    assert settled(box)["disc"]["is_cdr"]


def test_what_keeps_a_rip_from_starting_is_told(make, told, monkeypatch):
    box = make()
    turn_on(box)
    insert(box, "one_match")
    assert settled(box)["needs_setup"] and told == ["Can't rip automatically"]
    box.set_up()
    monkeypatch.setattr(Folders, "problem", lambda self: "full")
    insert(box, "insert-again")
    settled(box)
    assert told == ["Can't rip automatically"] * 2


def test_a_failed_cd_is_ripped_again_when_it_is_put_back(box, told, monkeypatch):
    turn_on(box)
    insert(box, "scratched")
    first = box.state("failed")
    box.until(lambda: box.failed)
    # It stays in the drive, and doesn't start again by itself.
    assert box.drive()["state"] == "disc_ready"

    def cleaned(self, seconds, whole=SimulatedDisc.for_whipper):
        details = whole(self, seconds)
        return {k: v.replace("[4]", "[]") for k, v in details.items()}

    monkeypatch.setattr(SimulatedDisc, "for_whipper", cleaned)
    insert(box, "insert-again")
    second = box.state("finished")
    assert second["id"] != first["id"] and second["title"] == first["title"]
    box.until(lambda: not box.failed)  # as after Retry
    assert "You may already have this" not in told


def test_only_a_disc_that_was_put_in_starts(box):
    """Not one that a drive lost sight of, or that came with the drive."""
    turn_on(box)
    seen = []
    manager = box.app.state.manager
    slot = manager.slot(box.drive()["id"])

    async def identify(slot, drive, new, put_in):
        seen.append(put_in)

    manager._identify = identify
    view = next(d for d in manager._monitor.drives if d.id == box.drive()["id"])

    async def look(*states):
        from dataclasses import replace

        for state in states:
            manager._drives_seen([replace(view, state=state)])

    ready, empty = DriveState.DISC_READY, DriveState.NO_DISC
    gone, opened = DriveState.NOT_CONNECTED, DriveState.TRAY_OPEN
    manager._monitor.on_look = lambda _: None
    for states in (
        (empty, empty, ready),
        (empty, ready),
        (opened, ready),
        (gone, ready),
        (gone, empty, DriveState.READING, ready),
        (opened, empty, DriveState.READING, ready),
    ):
        slot.has_disc, slot.looks_empty = True, 0
        box.client.portal.call(look, *states)
    box.until(lambda: len(seen) == 6)
    assert seen == [True, False, True, False, False, True]


def test_the_country_must_be_a_code(box):
    ripping = box.get("settings")["ripping"]
    for bad in ("us", "USA", "United States"):
        body = ripping | {"country": bad}
        assert box.client.put("/api/settings/ripping", json=body).status_code == 422


def test_a_disc_for_analyzing_the_drive_isnt_ripped(box):
    box.client.put("/api/settings/ripping", json={"automatic": True})
    address = f"/api/drives/{box.drive()['id']}/setting-up"
    assert box.client.put(address, json={"waiting": True}).status_code == 204
    box.insert("one_match")
    time.sleep(0.5)
    assert box.drive()["rip"] is None
    # Once that is over, or was left for later, the next one is.
    assert box.client.put(address, json={"waiting": False}).status_code == 204
    box.post("simulation/SIM0000/open")
    box.until(lambda: box.drive()["state"] == "tray_open")
    box.post("simulation/SIM0000/one_match")
    box.until(lambda: box.drive()["rip"])


def unreachable(monkeypatch) -> None:
    async def others(self, group, track_count):
        raise LookupFailed("simulated")

    monkeypatch.setattr(SimulatedMusicBrainz, "others", others)


def list_others(box: Box) -> int:
    return box.post(f"drives/{box.drive()['id']}/other-releases")


def test_the_album_has_other_releases(box, told):
    turn_on(box)
    insert(box, "other_releases")
    disc = settled(box)["disc"]
    assert (disc["doubt"], disc["suggested"]) == ("others", None)
    assert [r["date"] for r in disc["others"]] == ["2004-03-08", "2004-05"]
    assert told == ["Check the release"]


def test_a_barcode_doesnt_rule_out_other_releases(box, told, monkeypatch):
    kind = type(box.app.state.manager._detector)
    monkeypatch.setattr(kind, "read_barcode", lambda self, device: "4012345678901")
    unreachable(monkeypatch)
    turn_on(box)
    insert(box, "one_match")
    assert settled(box)["disc"]["doubt"] == "others"


def test_it_asks_without_automatic_ripping_too(box, told):
    disc = box.insert("other_releases")
    assert (disc["doubt"], disc["suggested"]) == ("others", None)
    assert (box.rip(), box.reason) == (409, "choose_release")
    # Looking it up again doesn't make it any clearer.
    assert box.post(f"drives/{box.drive()['id']}/look-up") == 200
    assert box.drive()["disc"]["doubt"] == "others"
    assert told == ["Check the release"]


def test_rip_although_there_are_others(box, monkeypatch):
    unreachable(monkeypatch)  # it isn't even asked
    turn_on(box, pick_release=True)
    insert(box, "other_releases")
    assert box.state("finished")["chosen_by"] == "only_match"


def test_other_releases_cant_be_listed(box, told, monkeypatch):
    unreachable(monkeypatch)
    turn_on(box)
    insert(box, "one_match")
    disc = settled(box)["disc"]
    assert (disc["doubt"], disc["others"]) == ("others", None)
    assert told == ["Check the release"]
    assert (list_others(box), box.reason) == (409, "musicbrainz_unreachable")
    # The match itself can still be ripped.
    assert box.rip(release_id=disc["releases"][0]["id"]) == 204
    box.state("finished")


def test_a_failed_cd_with_other_releases_is_retried(box):
    turn_on(box, pick_release=True)
    insert(box, "other_releases")
    rip = box.state("finished")
    turn_on(box, pick_release=False)
    store = box.app.state.manager._store
    failed = store.get(rip["id"]).model_copy(update={"state": "failed"})
    box.app.state.manager._failed_before = lambda disc_id: failed
    seen = []

    async def again(drive_id, disc, rip, options):
        seen.append((disc.doubt, rip.id))

    box.app.state.manager._again = again
    insert(box, "insert-again")
    box.until(lambda: seen)
    assert seen == [(None, rip["id"])]


def test_choosing_another_release(box, told):
    change(box, pick_release=True)
    disc = box.insert("other_releases")
    match = disc["releases"][0]["id"]
    assert (disc["suggested"], disc["doubt"], disc["others"]) == (match, None, None)
    assert told == []
    assert list_others(box) == 204
    others = box.drive()["disc"]["others"]
    assert len(others) == 2 and match not in [r["id"] for r in others]
    assert others[1]["tracks"] == []
    chosen = {"release_id": others[1]["id"], "disc_number": others[1]["disc_number"]}
    assert box.rip(**chosen) == 204
    assert box.state("finished")["release_id"] == others[1]["id"]


def test_the_album_has_no_other_releases(box):
    box.insert("one_match")
    assert list_others(box) == 204
    assert box.drive()["disc"]["others"] == []


def test_the_barcode_of_another_release(box, monkeypatch):
    kind = type(box.app.state.manager._detector)
    monkeypatch.setattr(kind, "read_barcode", lambda self, device: STORED)
    box.insert("other_releases")
    assert list_others(box) == 204
    disc = box.drive()["disc"]
    assert disc["same_barcode"] == [disc["others"][1]["id"]]


def test_another_release_may_be_in_the_library(box):
    folder = box.folder / "output" / "finished" / "Oren Vale" / "Cellar Door (2004)"
    folder.mkdir(parents=True)
    (folder / "01. Cellar Door.flac").write_text("music")
    box.app.state.manager._library = None  # as if gwhipper had just started
    box.insert("other_releases")
    assert list_others(box) == 204
    disc = box.drive()["disc"]
    assert disc["others"][0]["folder"] == "Oren Vale/Cellar Door (2004)"


def two_cds(box, monkeypatch, of_the_match: bool) -> dict:
    """MusicBrainz lists a release with two CDs that both fit."""
    change(box, pick_release=True)  # so that they are only listed when asked for
    disc = box.insert("other_releases")
    original = SimulatedMusicBrainz.others

    async def others(self, group, track_count):
        found = (await original(self, group, track_count))[-1]
        if of_the_match:
            found = found.model_copy(update={"id": disc["releases"][0]["id"]})
        return [
            found.model_copy(update={"disc_number": n, "disc_total": 2}) for n in (1, 2)
        ]

    monkeypatch.setattr(SimulatedMusicBrainz, "others", others)
    folder = box.folder / "output" / "finished" / "Oren Vale" / "Cellar Door (Disc 1)"
    folder.mkdir(parents=True)
    box.app.state.manager._library = None
    assert list_others(box) == 204
    return box.drive()["disc"]


def test_only_one_of_two_cds_is_in_the_library(box, monkeypatch):
    first, second = two_cds(box, monkeypatch, of_the_match=False)["others"]
    assert (first["disc_number"], second["disc_number"]) == (1, 2)
    assert first["folder"] and second["folder"] is None


def test_the_other_cd_of_the_release_that_matches(box, monkeypatch):
    """The disc ID may have been added to the wrong CD of the right release."""
    [other] = two_cds(box, monkeypatch, of_the_match=True)["others"]
    assert other["disc_number"] == 2


def test_a_second_try_finds_no_other_releases(box, monkeypatch):
    with monkeypatch.context() as patch:
        unreachable(patch)
        turn_on(box)
        insert(box, "one_match")
        assert settled(box)["disc"]["doubt"] == "others"
    assert list_others(box) == 204
    disc = box.drive()["disc"]
    assert (disc["doubt"], disc["others"]) == (None, [])
    assert disc["suggested"] == disc["releases"][0]["id"]


def test_the_disc_is_swapped_while_its_others_are_listed(box, monkeypatch):
    original = SimulatedMusicBrainz.others
    change(box, pick_release=True)

    async def others(self, group, track_count):
        found = await original(self, group, track_count)
        manager = box.app.state.manager
        slot = manager.slot(box_id)
        slot.disc = slot.disc.model_copy(update={"id": "another"})
        return found

    box.insert("other_releases")
    box_id = box.drive()["id"]
    monkeypatch.setattr(SimulatedMusicBrainz, "others", others)
    assert (list_others(box), box.reason) == (409, "no_disc")
    assert box.drive()["disc"]["others"] is None


def test_nothing_to_list_others_for(box):
    assert (list_others(box), box.reason) == (409, "no_disc")
    box.insert("unknown")
    assert (list_others(box), box.reason) == (409, "no_disc")
