import os
import time
from pathlib import Path

import pytest

from gwhipper.library import index as index_module
from gwhipper.library.index import LibraryIndex, read_library
from gwhipper.metadata.model import Release


def library(tmp_path, *folders):
    for folder in folders:
        (tmp_path / folder).mkdir(parents=True)
    return read_library(tmp_path)


def release(artist="Ida Vance", title="Paper Moons", **changes):
    return Release(id="abc", artist=artist, title=title, **changes)


@pytest.mark.parametrize(
    "folder",
    [
        "Ida Vance/Paper Moons",
        "Ida Vance/Paper Moons (1999)",
        "Ida Vance/1999 - Paper Moons",
        "Ida Vance/[1999] Paper Moons (Deluxe Edition) [FLAC]",
        "Ida Vance/Paper Moons - Remastered",
        "ida vance - paper moons [FLAC]",
        "Ida Vance - 1999 - Paper Moons",
        "FLAC/V/Ida Vance/Paper Moons",
        "Vance, Ida/Paper_Moons",
        "Ida Vance/Ida Vance - Paper Moons",
        "album/Ida Vance - Paper Moons",
        "Ída Vance/PAPER  MOONS!",
    ],
)
def test_the_same_album_under_other_names(tmp_path, folder):
    found = library(tmp_path, folder).find(release(sort_artist="Vance, Ida"))
    assert found == folder


@pytest.mark.parametrize(
    "folder",
    [
        "Ida Vance/Paper Moons Live",
        "Ida Vance/Harbour Lights",
        "Someone Else/Paper Moons",
        "Paper Moons",
        "Ida Vance",
        "Paper Moons/Ida Vance",
        ".trash/Ida Vance/Paper Moons",
    ],
)
def test_other_albums(tmp_path, folder):
    assert library(tmp_path, folder).find(release()) is None


@pytest.mark.parametrize(
    ("folder", "artist", "title"),
    [
        ("Beatles, The/Help_", "The Beatles", "Help!"),
        ("Beatles/Help!", "The Beatles", "Help!"),
        ("AC_DC/Back in Black", "AC/DC", "Back in Black"),
        ("Taylor Swift/1989", "Taylor Swift", "1989"),
        ("Taylor Swift/1989 (2014)", "Taylor Swift", "1989"),
        (
            "Oasis/(What's the Story) Morning Glory_ (1995)",
            "Oasis",
            "(What\u2019s the Story) Morning Glory?",
        ),
        ("Cher/Cher", "Cher", "Cher"),
        ("Simon and Garfunkel/Bookends", "Simon & Garfunkel", "Bookends"),
        ("Compilations/Now 1", "Various Artists", "Now 1"),
        ("VA - Now 1", "Various Artists", "Now 1"),
        ("坂本龍一/音楽図鑑", "坂本龍一", "音楽図鑑"),
    ],
)
def test_awkward_names(tmp_path, folder, artist, title):
    assert library(tmp_path, folder).find(release(artist, title)) == folder


def test_names_without_letters_never_match_each_other(tmp_path):
    assert library(tmp_path, "!!!/_").find(release("???", "...")) is None


def test_several_discs(tmp_path):
    def disc(number, total=2):
        return release(disc_number=number, disc_total=total)

    found = library(
        tmp_path,
        "Ida Vance/Paper Moons (2014)/Disc 1",
        "Oren Vale/Night Ferry",
        "Mara Holt/Second Spring (CD 02)",
        "Elin Marsh/Slow Weather/cd3",
    )
    assert found.find(disc(1)) == "Ida Vance/Paper Moons (2014)/Disc 1"
    assert found.find(disc(2)) is None
    # Its folder doesn't say which discs are there.
    whole = {"artist": "Oren Vale", "title": "Night Ferry"}
    assert found.find(disc(2).model_copy(update=whole)) == "Oren Vale/Night Ferry"
    named = {"artist": "Mara Holt", "title": "Second Spring"}
    assert found.find(disc(1).model_copy(update=named)) is None
    assert found.find(disc(2).model_copy(update=named))
    small = {"artist": "Elin Marsh", "title": "Slow Weather"}
    assert (
        found.find(disc(3, 3).model_copy(update=small)) == "Elin Marsh/Slow Weather/cd3"
    )
    # An edition with one disc could be any of them.
    assert found.find(release()) == "Ida Vance/Paper Moons (2014)/Disc 1"


def test_a_folder_that_is_gone_no_longer_counts(tmp_path):
    found = library(tmp_path, "Ida Vance/Paper Moons")
    (tmp_path / "Ida Vance/Paper Moons").rmdir()
    assert found.find(release()) is None


def test_only_folder_names_are_read(tmp_path, monkeypatch):
    (tmp_path / "Ida Vance").mkdir()
    (tmp_path / "Ida Vance" / "Paper Moons").write_text("a file")
    monkeypatch.setattr("builtins.open", None)
    assert read_library(tmp_path).find(release()) is None


def test_links_that_go_in_circles(tmp_path):
    (tmp_path / "Ida Vance" / "Paper Moons").mkdir(parents=True)
    try:
        (tmp_path / "Ida Vance" / "again").symlink_to(tmp_path)
    except OSError:
        pytest.skip("Windows doesn't let everyone make links")
    assert read_library(tmp_path).find(release()) == "Ida Vance/Paper Moons"


def test_a_folder_that_cant_be_read_is_skipped(tmp_path, monkeypatch):
    scan = os.scandir

    def refuse(path):
        if str(path).endswith("Private"):
            raise PermissionError
        return scan(path)

    monkeypatch.setattr(index_module.os, "scandir", refuse)
    assert library(tmp_path, "Private/x", "Ida Vance/Paper Moons").find(release())
    with pytest.raises(OSError):
        read_library(tmp_path / "missing")


def test_long_titles_take_no_time():
    began = time.perf_counter()
    index = LibraryIndex(Path())
    for part in (" ", " (", "-", "the ", "disc 1 "):
        title = "A" + part * (1000 // len(part)) + "B"
        index.find(release(title=title, artist=title))
    assert time.perf_counter() - began < 2
