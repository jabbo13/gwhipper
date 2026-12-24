"""CDs that MusicBrainz doesn't recognize: finding, typing, Pending and tagging."""

import errno
import shutil
from pathlib import Path

import pytest
from mutagen.flac import FLAC

from gwhipper.metadata.model import Details, Release, ReleaseTrack, TrackNames
from gwhipper.rips import finishing
from gwhipper.rips import manager as manager_module
from gwhipper.rips.folders import Folders
from gwhipper.settings import CoverArt
from gwhipper.simulation import DiscKind
from tests.conftest import Box

TITLES = [f"Song {n}" for n in range(1, 8)]
TYPED = {"album": "Kitchen Tapes", "artist": "The Low Tides", "year": "2009"}
FOLDER = "The Low Tides/Kitchen Tapes (2009)"


def typed(titles=(), **changes) -> dict:
    return TYPED | {"tracks": [{"title": title} for title in titles]} | changes


def put(box: Box, rip_id: int, details: dict) -> int:
    reply = box.client.put(f"/api/rips/{rip_id}/details", json=details)
    box.reason = reply.json()["detail"] if reply.status_code >= 400 else None
    return reply.status_code


def pending(box: Box) -> list:
    return box.app.state.manager.pending


def music(box: Box, where: str, folder: str) -> dict[str, FLAC]:
    found = (box.folder / "output" / where / folder).glob("*.flac")
    return {path.name: FLAC(path) for path in sorted(found)}


def test_no_rip_without_a_name(box, told):
    disc = box.insert("unknown")
    assert disc["lookup"] == "none" and told == ["No release matches"]
    assert box.rip() == 409
    for bad in (
        {"album": "Kitchen Tapes"},
        {"album": "  ", "artist": "The Low Tides"},
        typed(year="09"),
        typed(disc_number=3, disc_total=2),
        typed(album="x" * 301),
    ):
        assert box.rip(details=bad) == 422
    assert box.drive()["rip"] is None


def test_typed_with_every_title_goes_to_the_library(box, told):
    box.insert("unknown")
    assert box.rip(details=typed(TITLES)) == 204
    rip = box.state("finished")
    assert (rip["title"], rip["artist"]) == ("Kitchen Tapes", "The Low Tides")
    assert rip["details"]["tracks"][0]["title"] == "Song 1"
    assert box.files("finished") == [FOLDER]
    files = music(box, "finished", FOLDER)
    assert list(files) == [f"0{n}. Song {n}.flac" for n in range(1, 8)]
    tags = files["02. Song 2.flac"]
    assert tags["ALBUM"] == ["Kitchen Tapes"] and tags["TITLE"] == ["Song 2"]
    assert tags["TRACKNUMBER"] == ["2"] and tags["TRACKTOTAL"] == ["7"]
    assert tags["DATE"] == ["2009"] and tags["ARTIST"] == ["The Low Tides"]
    assert tags["MUSICBRAINZ_DISCID"] == [rip["disc_id"]]
    # Playing finds the files under their new names.
    assert box.client.get(f"/api/rips/{rip['id']}/tracks/2").status_code == 200
    assert pending(box) == [] and told[-1] == "Rip finished"


def test_without_titles_it_waits_until_they_are_there(box):
    box.insert("unknown")
    assert box.rip(details=typed(TITLES[:3])) == 204
    rip = box.state("pending")
    assert rip["tracks"][3]["title"] == "Unknown Track 4"
    assert box.files("finished") == [] and box.files("pending") == [FOLDER]
    assert box.client.get(f"/api/rips/{rip['id']}/tracks/4").status_code == 200
    box.until(lambda: pending(box))

    # The page sends back what it was given, with changes.
    assert rip["has_files"] and put(box, rip["id"], rip["details"]) == 204
    assert put(box, rip["id"], typed(TITLES[:5])) == 204
    assert box.files("pending") == [FOLDER]
    assert box.drive()["rip"]["details"]["tracks"][4]["title"] == "Song 5"
    assert put(box, rip["id"], typed(TITLES, album="Other")) == 204
    assert box.files("finished") == ["The Low Tides/Other (2009)"]
    assert pending(box) == [] and box.drive()["rip"]["state"] == "finished"
    assert not list((box.folder / "output" / "pending").iterdir())
    # From now on, it's part of the library, and gwhipper leaves it alone.
    assert (put(box, rip["id"], typed(TITLES)), box.reason) == (409, "already_done")
    assert box.post(f"rips/{rip['id']}/to-library") == 409


def test_moving_to_the_library_anyway(box):
    box.insert("unknown")
    box.rip(details=typed(TITLES[:6]))
    rip = box.state("pending")["id"]
    box.until(lambda: pending(box))
    assert box.post(f"rips/{rip}/clear") == 204
    assert box.post(f"rips/{rip}/to-library") == 204
    assert "07. Unknown Track 7.flac" in music(box, "finished", FOLDER)
    # It was cleared from its card, and doesn't come back.
    assert box.drive()["rip"] is None
    assert not any(r["on_card"] for r in box.database.rows("SELECT * FROM rips"))


def test_a_compilation(box):
    box.insert("unknown")
    tracks = [{"title": t, "artist": f"Band {t[-1]}"} for t in TITLES]
    details = {"album": "Mix", "various": True, "tracks": tracks[:6]}
    details["tracks"] = [*tracks[:6], {"title": "Song 7"}]
    assert box.rip(details=details) == 204
    rip = box.state("pending")  # one artist is missing
    box.until(lambda: pending(box))
    assert put(box, rip["id"], details | {"tracks": tracks}) == 204
    assert box.files("finished") == ["Various Artists/Mix"]
    files = music(box, "finished", "Various Artists/Mix")
    tags = files["01. Band 1 - Song 1.flac"]
    assert tags["ARTIST"] == ["Band 1"] and tags["ALBUMARTIST"] == ["Various Artists"]


def test_titles_can_be_added_while_it_rips(make):
    slow = make(seconds=0.5)
    slow.set_up()
    slow.insert("unknown")
    slow.rip(details=typed())
    rip = slow.state("ripping")
    assert put(slow, rip["id"], typed(TITLES)) == 204
    assert slow.drive()["rip"]["tracks"][6]["title"] == "Song 7"
    slow.state("finished")
    assert len(music(slow, "finished", FOLDER)) == 7


def test_finding_a_release(box):
    box.insert("unknown")
    path = f"/api/drives/{box.drive()['id']}/search"

    def search(**words):
        return box.client.post(path, json=words).json()["releases"]

    assert search(artist="nobody") == []
    fits, other = search(artist="low tides", album="kitchen")
    assert fits["fits"] and not other["fits"] and other["track_count"] == 10
    assert search(barcode="4012345678901 ")[0]["fits"]
    choice = {"release_id": other["id"], "disc_number": 1}
    assert (box.rip(**choice), box.reason) == (409, "tracks_differ")
    choice["release_id"] = fits["id"]
    assert box.rip(**choice) == 204
    rip = box.state("finished")
    assert rip["release_id"] == fits["id"] and rip["details"] is None
    assert box.files("finished") == ["The Low Tides/Kitchen Tapes (2004)"]
    # What MusicBrainz says can't be changed by typing.
    assert put(box, rip["id"], typed(TITLES)) == 409


def test_checking_again_after_adding_the_disc(box):
    box.insert("unknown")
    path = f"/api/drives/{box.drive()['id']}/look-up"
    assert box.client.post(path).json() == {"lookup": "none"}
    assert box.post("simulation/SIM0000/add-to-musicbrainz") == 204
    assert box.client.post(path).json() == {"lookup": "found"}
    assert box.rip() == 204
    assert box.state("finished")["title"] == "Kitchen Tapes"


def test_a_cdr_keeps_what_was_typed(box, told):
    box.insert("unknown")
    discs = box.app.state.monitor._detector._discs
    disc = discs["/dev/sr0"]
    discs["/dev/sr0"] = type(disc)(DiscKind.CDR, disc.toc, (), disc.unlinked)
    assert box.rip(details=typed(TITLES)) == 204
    box.until(lambda: box.drive()["disc"]["is_cdr"] and not box.drive()["rip"])
    assert box.drive()["disc"]["wanted"]["title"] == "Kitchen Tapes"
    assert told[-1] == "This is a CD-R"
    assert box.rip(allow_cdr=True) == 204
    assert box.state("finished")["details"]["tracks"][6]["title"] == "Song 7"


def test_the_library_warning_comes_once_the_name_is_known(box):
    (box.folder / "output" / "finished" / "The Low Tides" / "Kitchen Tapes").mkdir(
        parents=True
    )
    box.insert("unknown")
    path = f"/api/drives/{box.drive()['id']}/rip"
    reply = box.client.post(path, json={"details": typed(TITLES)})
    assert reply.status_code == 409 and reply.json() == {
        "detail": "already_have",
        "folder": "The Low Tides/Kitchen Tapes",
    }
    assert box.rip(details=typed(TITLES), already_have=True) == 204
    box.state("finished")
    # The same CD again: known by its disc ID, whatever it is called this time.
    box.insert("insert-again")
    assert box.rip(details=typed(TITLES, album="Something else")) == 409


def test_a_failed_rip_keeps_what_was_typed(box, monkeypatch):
    def failing(command, *_):
        raise OSError("no whipper")

    box.insert("unknown")
    usual = manager_module.run_whipper
    monkeypatch.setattr(manager_module, "run_whipper", failing)
    box.rip(details=typed(TITLES[:2]))
    rip = box.state("failed")
    assert rip["details"]["tracks"][1]["title"] == "Song 2"
    monkeypatch.setattr(manager_module, "run_whipper", usual)
    box.until(lambda: box.failed)
    assert box.post(f"rips/{rip['id']}/retry") == 204
    again = box.state("pending")
    assert again["tracks"][1]["title"] == "Song 2"


def test_keeping_a_failed_rip_without_titles(box):
    disc = box.insert("scratched")
    typed_tracks = [{"title": f"T{n}"} for n in range(disc["track_count"])]
    options = {"max_retries": 1, "keep_going": True}
    box.rip(details=typed(), options=options)
    rip = box.state("failed")["id"]
    box.until(lambda: box.failed)
    assert box.post(f"rips/{rip}/keep") == 204
    assert box.files("pending") == [FOLDER] and box.failed == []
    settings = {"mark_incomplete": True}
    assert box.client.put("/api/settings/ripping", json=settings).status_code == 204
    assert put(box, rip, typed() | {"tracks": typed_tracks}) == 204
    assert box.files("finished") == [f"{FOLDER} (incomplete)"]
    assert "04. T3.flac" not in music(box, "finished", f"{FOLDER} (incomplete)")


def test_deleting_a_pending_rip(box):
    box.insert("unknown")
    box.rip(details=typed())
    rip = box.state("pending")["id"]
    box.until(lambda: pending(box))
    assert box.client.delete(f"/api/rips/{rip}").status_code == 204
    assert pending(box) == [] and box.drive()["rip"] is None
    assert not list((box.folder / "output" / "pending").iterdir())
    assert box.client.delete(f"/api/rips/{rip}").status_code == 409


def test_a_library_that_is_full_loses_nothing(box, monkeypatch):
    box.insert("unknown")
    box.rip(details=typed())
    rip = box.state("pending")["id"]
    box.until(lambda: pending(box))
    usual = Folders.complete

    def full(*_):
        raise OSError(errno.ENOSPC, "full")

    monkeypatch.setattr(Folders, "complete", full)
    assert (put(box, rip, typed(TITLES)), box.reason) == (409, "cant_move")
    (waiting,) = pending(box)
    assert waiting.album.has_every_name and waiting.tracks[0].file == "01. Song 1.flac"
    assert box.client.get(f"/api/rips/{rip}/tracks/1").status_code == 200
    monkeypatch.setattr(Folders, "complete", usual)
    assert box.post(f"rips/{rip}/to-library") == 204
    assert len(music(box, "finished", FOLDER)) == 7


def test_nameless_rips_from_before(tmp_path, make):
    first = make()
    first.set_up()
    first.insert("unknown")
    first.rip(details=typed())
    rip = first.state("pending")["id"]
    first.close()
    output = tmp_path / "output"
    (output / "unknown").mkdir()
    source = output / "pending" / FOLDER
    source.rename(output / "unknown" / "Unknown Artist - x")
    shutil.rmtree(output / "pending")
    from gwhipper.database import Database

    database = Database(tmp_path / "gwhipper.db")
    with database.change() as db:
        db.execute(
            "UPDATE rips SET album = NULL, names = NULL, title = 'Unknown disc', "
            "artist = '', folder = 'Unknown Artist - x'"
        )
    database.close()
    again = make()
    (waiting,) = pending(again)
    assert waiting.album is None and not (output / "unknown").exists()
    assert again.client.get(f"/api/rips/{rip}/tracks/1").status_code == 200
    assert again.post(f"rips/{rip}/to-library") == 409
    assert again.reason == "needs_details"
    assert put(again, rip, typed(TITLES)) == 204
    assert again.files("finished") == [FOLDER]


# --- Naming and tagging

JPEG = (
    b"\xff\xd8\xff\xe0\x00\x04\x00\x00"
    b"\xff\xc0\x00\x0b\x08\x01\xf4\x01\xf0\x01\x01\x11\x00" + b"\0" * 40
)


def album(folder: Path, hidden: bool = False) -> Path:
    """What whipper leaves behind for a disc that it doesn't know."""
    folder.mkdir()
    tone = Path(finishing.__file__).parents[1] / "whipper" / "pretend.flac"
    names = [f"0{n}. Unknown Track {n}.flac" for n in (1, 2)]
    for name in (["00. Unknown Track 0.flac"] if hidden else []) + names:
        shutil.copy(tone, folder / name)
    cue = [f'FILE "{name}" WAVE\n  TRACK 01 AUDIO' for name in names]
    (folder / "Unknown Artist - x.cue").write_bytes("\n".join(cue).encode())
    lines = [f"#EXTINF:12,{name}\n{name}\n" for name in names]
    (folder / "Unknown Artist - x.m3u").write_bytes(
        ("#EXTM3U\n" + "".join(lines)).encode()
    )
    (folder / "Unknown Artist - x.log").write_text("Unknown Track 1\nSHA-256: 1")
    return folder


def release(**changes) -> Release:
    tracks = (
        ReleaseTrack(title='A "B"/C?', artist="One", tags={"COMPOSER": ("X", "Y")}),
        ReleaseTrack(title="Élan", artist="Two"),
    )
    values = {
        "id": "r",
        "title": "Title",
        "artist": "One",
        "tracks": tracks,
        "tags": {"MUSICBRAINZ_ALBUMID": ("r",)},
        "disc_number": 2,
        "disc_total": 3,
    }
    return Release(**(values | changes))


def test_everything_that_whipper_would_write(tmp_path):
    folder = album(tmp_path / "album", hidden=True)
    for _ in range(2):  # a second time changes nothing
        names = finishing.name_files(folder, release(), "x", "%t. %n", True)
        finishing.add_cover(folder, CoverArt.COMPLETE, JPEG)
    assert names[1] == "01. A _B__C_.flac" and names[2] == "02. Élan.flac"
    first = FLAC(folder / names[1])
    assert first["COMPOSER"] == ["X", "Y"] and first["MUSICBRAINZ_ALBUMID"] == ["r"]
    assert first["TITLE"] == ['A "B"/C?'] and "DATE" not in first
    assert first["DISCNUMBER"] == ["2"] and first["DISCTOTAL"] == ["3"]
    (picture,) = first.pictures
    assert (picture.width, picture.height, picture.type) == (496, 500, 3)
    assert (folder / "cover.jpg").read_bytes() == JPEG
    start = folder / "One - Title (Disc 2 of 3)"
    cue = Path(f"{start}.cue").read_text(encoding="utf-8")
    assert 'FILE "01. A _B__C_.flac" WAVE' in cue and "Unknown" not in cue
    playlist = Path(f"{start}.m3u").read_text(encoding="utf-8").splitlines()
    assert playlist[3:] == ["#EXTINF:12,02. Élan.flac", "02. Élan.flac"]
    # Its checksum would no longer be right.
    assert Path(f"{start}.log").read_text() == "Unknown Track 1\nSHA-256: 1"
    assert FLAC(folder / names[0])["TITLE"] == ["Hidden Track One Audio"]
    assert len(list(folder.iterdir())) == 7


def test_stopping_halfway_is_not_the_end(tmp_path, monkeypatch):
    folder = album(tmp_path / "album")
    usual, left = Path.rename, [1]

    def breaks(self, target):
        if not left:
            raise OSError("the power went out")
        left.pop()
        return usual(self, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", breaks)
        with pytest.raises(OSError):
            finishing.name_files(folder, release(), "x", "%n %t", True)
    names = finishing.name_files(folder, release(), "x", "%n %t", True)
    assert names[2] == "Élan 02.flac"
    cue = (folder / "One - Title (Disc 2 of 3).cue").read_text(encoding="utf-8")
    assert all(name in cue and (folder / name).exists() for name in names.values())


def test_names_cant_leave_the_folder(tmp_path):
    folder = album(tmp_path / "album")
    tracks = (
        ReleaseTrack(title="../../escape", artist="A"),
        ReleaseTrack(title="x" * 400, artist="A"),
    )
    finishing.name_files(folder, release(tracks=tracks), "x", "%n %t", False)
    assert [p.name for p in tmp_path.iterdir()] == ["album"]
    assert len(list(folder.glob("*.flac"))) == 2


def test_what_was_typed_survives_the_round_trip():
    details = Details(
        album="A",
        various=True,
        disc_number=1,
        disc_total=2,
        tracks=(TrackNames(title="T", artist="X"),),
    )
    back = Details.of(details.as_release(2))
    assert back.tracks[0] == details.tracks[0] and len(back.tracks) == 2
    assert back.various and back.artist == "" and back.disc_total == 2
