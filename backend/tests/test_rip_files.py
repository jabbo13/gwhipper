import errno
from pathlib import Path

import pytest

from gwhipper.rips import folders as folders_module
from gwhipper.rips.folders import FolderProblem, Folders


@pytest.fixture
def folders(tmp_path):
    return Folders(tmp_path)


ALBUM = "Artist/Title (2014)"


def work(folders, rip_id=1, files=("01. A.flac",)):
    album = folders.prepare(rip_id).files / "album"
    album.mkdir(parents=True)
    for file in files:
        (album / file).write_text(f"rip {rip_id}")
    return album


def names(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.flac"))


def test_a_finished_rip_moves_and_leaves_nothing_behind(folders):
    work(folders, files=("01. A.flac", "cover.jpg", "02. B.flac.part"))
    assert folders.finish(1, ALBUM, True) == ALBUM
    done = folders.library / ALBUM
    assert {p.name for p in done.iterdir()} == {"01. A.flac", "cover.jpg"}
    assert not list(folders.working.iterdir())


def test_nothing_is_ever_overwritten(folders):
    for rip_id in (1, 2, 3):
        work(folders, rip_id)
        folders.finish(rip_id, ALBUM, True)
    found = names(folders.library)
    assert found == [f"{ALBUM}{n}/01. A.flac" for n in (" (2)", " (3)", "")]
    assert (folders.library / ALBUM / "01. A.flac").read_text() == "rip 1"


def test_a_later_disc_joins_its_album(folders):
    before = folders.library / ALBUM / "Disc 1"
    before.mkdir(parents=True)
    (before / "mine.flac").write_text("mine")
    for rip_id, disc in ((1, 2), (2, 1)):
        work(folders, rip_id)
        folders.finish(rip_id, f"{ALBUM}/Disc {disc}", True)
    found = {p.name for p in (folders.library / ALBUM).iterdir()}
    assert found == {"Disc 1", "Disc 1 (2)", "Disc 2"}
    assert [p.name for p in before.iterdir()] == ["mine.flac"]


def test_a_library_of_its_own(tmp_path):
    folders = Folders(tmp_path / "output", tmp_path / "music")
    work(folders, 1)
    work(folders, 2)
    assert folders.finish(1, ALBUM, named=True) == ALBUM
    assert folders.finish(2, "Unknown Artist - x", named=False)
    assert names(tmp_path / "music") == [f"{ALBUM}/01. A.flac"]
    assert names(folders.pending) == ["Unknown Artist - x/01. A.flac"]
    assert folders.in_library(ALBUM) and not folders.in_library("Gone")
    assert not folders.in_library("../output") and not folders.in_library("")


def other_disk(monkeypatch):
    """Renaming works within the library, but not into it."""
    rename = Path.rename

    def refuse(self, target):
        if self.parent.name == "files":
            raise OSError(errno.EXDEV, "another disk")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", refuse)


def test_moving_to_another_disk(folders, monkeypatch):
    other_disk(monkeypatch)
    work(folders)
    assert folders.finish(1, ALBUM, True) == ALBUM
    assert [p.name for p in (folders.library / "Artist").iterdir()] == ["Title (2014)"]
    assert (folders.library / ALBUM / "01. A.flac").read_text() == "rip 1"


def test_a_copy_that_fails_halfway_leaves_no_trace(folders, monkeypatch):
    other_disk(monkeypatch)

    def full(*_, **__):
        raise OSError(errno.ENOSPC, "full")

    monkeypatch.setattr(folders_module.shutil, "copyfile", full)
    album = work(folders)
    (folders.library / "Empty").mkdir(parents=True)
    for wanted in (ALBUM, "Empty/Title"):
        with pytest.raises(OSError):
            folders.finish(1, wanted, True)
    assert (album / "01. A.flac").exists() and folders.has_work(1)
    # A folder that was there before stays, even if it's empty.
    assert [p.name for p in folders.library.rglob("*")] == ["Empty"]


def test_a_rip_without_music_is_not_kept(folders):
    work(folders, files=("Artist - Title.toc",))
    assert folders.set_aside(1, ALBUM) is None
    assert not folders.failed.exists()


def test_keeping_and_deleting_failed_rips(folders):
    for rip_id in (1, 2, 3, 4):
        work(folders, rip_id)
    kept, deleted, partial = (folders.set_aside(n, ALBUM) for n in (1, 2, 3))
    unknown = folders.set_aside(4, "Unknown Artist - x")
    assert folders.keep(kept, ALBUM, True, incomplete=False) == ALBUM
    # The number it had among the failed rips doesn't follow it.
    assert folders.keep(partial, ALBUM, True, True) == f"{ALBUM} (incomplete)"
    folders.keep(unknown, "Unknown Artist - x", False, False)
    folders.delete(deleted)
    assert len(names(folders.library)) == 2 and len(names(folders.pending)) == 1
    assert not list(folders.failed.iterdir())


def test_rips_inside_each_other_stay_apart(folders):
    """An album and one disc of a set can have the same name."""
    for rip_id in range(1, 7):
        work(folders, rip_id)
    disc = f"{ALBUM}/Disc 1"
    assert [folders.set_aside(1, ALBUM), folders.set_aside(2, disc)] == [ALBUM, disc]
    folders.delete(ALBUM)
    assert names(folders.failed) == [f"{disc}/01. A.flac"]
    folders.delete(disc)
    assert not list(folders.failed.iterdir())

    folders.set_aside(3, ALBUM)
    folders.set_aside(4, disc)
    assert folders.keep(ALBUM, ALBUM, True, False) == ALBUM
    assert names(folders.library) == [f"{ALBUM}/01. A.flac"]
    assert names(folders.failed) == [f"{disc}/01. A.flac"]

    folders.finish(5, ALBUM, False)
    folders.finish(6, disc, False)
    folders.delete(ALBUM, pending=True)
    assert names(folders.pending) == [f"{disc}/01. A.flac"]


def test_a_rip_that_cant_move_stays_with_the_one_inside_it(folders, monkeypatch):
    for rip_id, name in ((1, ALBUM), (2, f"{ALBUM}/Disc 1")):
        work(folders, rip_id)
        folders.set_aside(rip_id, name)
    before = names(folders.failed)

    def broken(*_):
        raise OSError("no space")

    monkeypatch.setattr(folders, "_move", broken)
    with pytest.raises(OSError, match="no space"):
        folders.keep(ALBUM, ALBUM, True, False)
    assert names(folders.failed) == before


@pytest.mark.parametrize("folder", ["", ".", "../finished", "album/..", "/etc/x", ".."])
def test_only_folders_of_failed_rips_can_be_deleted(folders, folder):
    keep = folders.library / "album" / "Precious"
    keep.mkdir(parents=True)
    folders.failed.mkdir()
    with pytest.raises(ValueError):
        folders.delete(folder)
    assert keep.exists() and folders.failed.exists()


def test_folder_problems(folders, monkeypatch, tmp_path):
    assert folders.problem() is None
    monkeypatch.setattr(folders_module, "SPACE_NEEDED", 10**18)
    assert folders.problem() is FolderProblem.FULL
    (tmp_path / "file").touch()
    assert Folders(tmp_path / "file").problem() is not None


def test_a_track_can_only_come_from_its_own_rip(tmp_path):
    folders = Folders(tmp_path)
    album = folders.library / "A" / "B"
    album.mkdir(parents=True)
    (album / "One 01.flac").write_text("one")
    (album / "02. A - Two.flac").write_text("two")
    (album / "02. A - Two.flac.part").write_text("unfinished")
    (tmp_path / "secret.flac").write_text("secret")

    def track(folder, number, name=None):
        return folders.track(1, folder, folders.library, number, name)

    assert track("A/B", 1, "One 01.flac").read_text() == "one"
    assert track("A/B", 2).read_text() == "two"  # from before names were kept
    assert track("A/B", 1) is None and track("A/B", 2, "02. A - Two.flac.part") is None
    assert track("A/Gone", 2) is None and track(None, 2) is None
    assert track("A/B", 1, "../../../secret.flac") is None
    for bad in ("../album", "/etc/x", "A/../..", ""):
        if bad:
            with pytest.raises(ValueError):
                track(bad, 1)
    try:
        (album / "03. A - Link.flac").symlink_to(tmp_path / "secret.flac")
    except OSError:
        return  # Windows doesn't let everyone make links
    assert track("A/B", 3) is None
