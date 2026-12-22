import errno
from pathlib import Path

import pytest

from gwhipper.rips import folders as folders_module
from gwhipper.rips.folders import FolderProblem, Folders


@pytest.fixture
def folders(tmp_path):
    return Folders(tmp_path)


def work(folders, rip_id=1, name="Artist - Title", files=("01. A.flac",)):
    album = folders.prepare(rip_id).files / "album" / name
    album.mkdir(parents=True)
    for file in files:
        (album / file).write_text(f"rip {rip_id}")
    return album


def test_a_finished_rip_moves_and_leaves_nothing_behind(folders):
    work(folders, files=("01. A.flac", "cover.jpg", "02. B.flac.part"))
    assert folders.finish(1) == "album/Artist - Title"
    done = folders.finished / "album" / "Artist - Title"
    assert {p.name for p in done.iterdir()} == {"01. A.flac", "cover.jpg"}
    assert not list(folders.working.iterdir())


def test_nothing_is_ever_overwritten(folders):
    for rip_id in (1, 2, 3):
        work(folders, rip_id)
        folders.finish(rip_id)
    names = sorted(p.name for p in (folders.finished / "album").iterdir())
    assert names == ["Artist - Title", "Artist - Title (2)", "Artist - Title (3)"]
    first = folders.finished / "album" / "Artist - Title" / "01. A.flac"
    assert first.read_text() == "rip 1"


def other_disk(monkeypatch):
    """Renaming works within the finished folder, but not into it."""
    rename = Path.rename

    def refuse(self, target):
        if self.parent.parent.name == "files":
            raise OSError(errno.EXDEV, "another disk")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", refuse)


def test_moving_to_another_disk(folders, monkeypatch):
    other_disk(monkeypatch)
    work(folders)
    assert folders.finish(1) == "album/Artist - Title"
    album = folders.finished / "album"
    assert [p.name for p in album.iterdir()] == ["Artist - Title"]
    assert (album / "Artist - Title" / "01. A.flac").read_text() == "rip 1"


def test_a_copy_that_fails_halfway_leaves_the_original(folders, monkeypatch):
    other_disk(monkeypatch)

    def full(*_, **__):
        raise OSError(errno.ENOSPC, "full")

    monkeypatch.setattr(folders_module.shutil, "copyfile", full)
    album = work(folders)
    with pytest.raises(OSError):
        folders.finish(1)
    assert (album / "01. A.flac").exists() and folders.has_work(1)
    assert not list((folders.finished / "album").iterdir())


def test_a_rip_without_music_is_not_kept(folders):
    work(folders, files=("Artist - Title.toc",))
    assert folders.set_aside(1) is None
    assert not (folders.failed / "album").exists()


def test_keeping_and_deleting_failed_rips(folders):
    work(folders, 1)
    work(folders, 2, name="Other")
    work(folders, 3)
    kept, deleted, partial = (folders.set_aside(n) for n in (1, 2, 3))
    assert folders.keep(kept, incomplete=False) == "album/Artist - Title"
    assert folders.keep(partial, incomplete=True).endswith("(2) (incomplete)")
    folders.delete(deleted)
    assert (folders.finished / "album" / "Artist - Title").is_dir()
    assert not list(folders.failed.iterdir())


@pytest.mark.parametrize(
    "folder", ["", "album", "../finished", "album/..", "/etc/x", "a/b/c", ".."]
)
def test_only_folders_of_failed_rips_can_be_deleted(folders, folder):
    keep = folders.finished / "album" / "Precious"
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
    album = folders.finished / "album" / "A - B"
    album.mkdir(parents=True)
    (album / "01. A - One.flac").write_text("one")
    (album / "02. A - Two.flac.part").write_text("unfinished")
    (tmp_path / "secret.flac").write_text("secret")
    found = folders.track(1, "album/A - B", False, 1)
    assert found and found.read_text() == "one"
    assert folders.track(1, "album/A - B", False, 2) is None
    assert folders.track(1, "album/Gone", False, 1) is None
    assert folders.track(1, None, False, 1) is None
    for bad in ("../album", "/etc/x", "album/../..", "album"):
        with pytest.raises(ValueError):
            folders.track(1, bad, False, 1)
    try:
        (album / "03. A - Link.flac").symlink_to(tmp_path / "secret.flac")
    except OSError:
        return  # Windows doesn't let everyone make links
    assert folders.track(1, "album/A - B", False, 3) is None
