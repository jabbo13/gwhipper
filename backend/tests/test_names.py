import pytest

from gwhipper.library.names import (
    Problem,
    examples,
    name_rip,
    problem_with,
    track_file,
)
from gwhipper.metadata.model import Release, ReleaseTrack
from gwhipper.settings import Arrangement, NamingSettings


def release(**changes):
    values = {
        "id": "abc",
        "title": "Paper Moons",
        "artist": "Ida Vance",
        "sort_artist": "Vance, Ida",
        "kind": "Album",
        "date": "2014-03-08",
        "catalog_numbers": ("TW 1", "TW 2"),
    }
    return Release(**(values | changes))


def named(settings=None, disc_id="disc", **changes):
    names = name_rip(release(**changes), disc_id, settings or NamingSettings())
    return names.folder, names.files


def custom(folder, files="%t. %n", **changes):
    return NamingSettings(
        arrangement=Arrangement.CUSTOM, folder=folder, files=files, **changes
    )


def test_the_arrangements():
    assert named() == ("Ida Vance/Paper Moons (2014)", "%t. %n")
    choose = {"arrangement": Arrangement.ARTIST_ALBUM}
    assert named(NamingSettings(**choose)) == ("Ida Vance/Paper Moons", "%t. %n")
    own = NamingSettings(arrangement=Arrangement.WHIPPER)
    assert named(own) == ("album/Ida Vance - Paper Moons", "%t. %a - %n")
    assert named(own, kind="")[0].startswith("unknown/")
    pattern = custom("%S/%y - %d [%C]", "%t %n")
    expected = ("Vance, Ida/2014 - Paper Moons (live) [TW 1, TW 2]", "%t %n")
    assert named(pattern, comment="live") == expected


def test_several_discs_get_folders():
    two = {"disc_number": 2, "disc_total": 3}
    assert named(**two)[0] == "Ida Vance/Paper Moons (2014)/Disc 2"
    assert named(custom("%A/%D"), **two)[0] == "Ida Vance/Paper Moons/Disc 2"
    # Someone who already uses the number doesn't get it twice.
    assert named(custom("%A/%D/CD%N"), **two)[0] == "Ida Vance/Paper Moons/CD2"
    # In the files alone, the next disc would find its folder taken.
    in_files = custom("%A/%D", "%N-%t %n")
    assert named(in_files, **two)[0] == "Ida Vance/Paper Moons/Disc 2"


def test_compilations_name_the_artist_of_each_track():
    various = {"artist": "Various Artists", "various": True}
    assert named(**various) == ("Various Artists/Paper Moons (2014)", "%t. %a - %n")
    assert named(custom("%A/%D", "%t %n"), **various)[1] == "%t %n"


@pytest.mark.parametrize("date", ["", "????", "0000"])
@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("%A/%D (%y)", "Ida Vance/Paper Moons"),
        ("%A/(%y) %D", "Ida Vance/Paper Moons"),
        ("%A/%y - %D", "Ida Vance/Paper Moons"),
        ("%A/%D - %y", "Ida Vance/Paper Moons"),
        ("%A/%D, %y", "Ida Vance/Paper Moons"),
        ("%A/%y/%D", "Ida Vance/Paper Moons"),
        ("%A/%D [%y, %N]", "Ida Vance/Paper Moons [1]"),
        ("%A/%D [%N, %y]", "Ida Vance/Paper Moons [1]"),
    ],
)
def test_a_missing_year_leaves_no_trace(date, pattern, expected):
    assert named(custom(pattern), date=date)[0] == expected


def test_a_missing_year_leaves_file_names_too():
    assert named(custom("%D", "%y - %t %n"), date="")[1] == "%t %n"
    assert named(custom("%D", "%t %n (%y)"), date="")[1] == "%t %n"
    assert named(custom("%D [%B]"))[0] == "Paper Moons"  # any other gap as well


def test_names_cant_leave_the_library():
    evil = {"artist": "../../etc", "title": ".."}
    folder, _ = named(custom("%A/%D"), **evil)
    assert folder == "_._.._etc/__"
    assert named(custom("%A/%D"), artist="/", title="...")[0] == "_/_._"
    assert named(custom("%A/%D"), artist="A\x00\nB", title="C")[0] == "A__B/C"


def test_characters_that_windows_refuses():
    odd = {"artist": "AC/DC", "title": 'What? "Yes": <1>|2*\\'}
    assert named(**odd)[0] == "AC_DC/What_ _Yes__ _1__2__ (2014)"
    linux = NamingSettings(windows_names=False)
    assert named(linux, **odd)[0] == 'AC_DC/What? "Yes": <1>|2*\\ (2014)'
    dots = {"artist": "R.E.M.", "title": "CON"}
    assert named(custom("%A/%D"), **dots)[0] == "R.E.M_/CON_"
    assert named(custom("%A/%D", windows_names=False), **dots)[0] == "R.E.M./CON"


def test_percent_signs_in_titles_are_only_text():
    assert named(custom("%A/%D"), title="100%A %y")[0] == "Ida Vance/100%A %y"


def test_long_names_still_fit():
    folder, _ = named(title="é" * 300)
    last = folder.split("/")[-1]
    assert len(last.encode()) <= 200 and last.startswith("éé")


@pytest.mark.parametrize("pattern", ["%n %t", "%d - %t. %n", "%t. %n"])
def test_long_names_keep_the_track_number(pattern):
    title = "日本" * 60
    tracks = tuple(ReleaseTrack(title=title, artist="A") for _ in range(3))
    long = release(title=title, tracks=tracks)
    files = name_rip(long, "disc", custom("%A/%D", pattern)).files
    made = [
        track_file(files, long, "disc", True, (n, title, "A", "A")) for n in (1, 2, 3)
    ]
    assert len(set(made)) == 3 and all(len(name.encode()) <= 200 for name in made)
    # Names that fit stay as they are.
    short = release(tracks=(ReleaseTrack(title="Song", artist="A"),))
    assert name_rip(short, "disc", custom("%A/%D", pattern)).files == pattern


@pytest.mark.parametrize(
    ("folder", "files", "expected"),
    [
        ("%A/%D", "%t %n", None),
        ("  ", "%t", ("folder", Problem.EMPTY)),
        ("%A/%D", "", ("files", Problem.EMPTY)),
        ("%A/%Q", "%t", ("folder", Problem.UNKNOWN_CODE)),
        ("%A/%D/%n", "%t", ("folder", Problem.UNKNOWN_CODE)),
        ("%A/%D 100%", "%t", ("folder", Problem.UNKNOWN_CODE)),
        ("%A/%D", "%t 100%%n", ("files", Problem.UNKNOWN_CODE)),
        ("%A", "%t", ("folder", Problem.NEEDS_ALBUM)),
        ("%A/%D", "%n", ("files", Problem.NEEDS_TRACK)),
        ("%A/%D", "%D/%t", ("files", Problem.NO_FOLDERS)),
        ("%A\\%D", "%t", ("folder", Problem.BAD_CHARACTER)),
        ("%A/%D", "%t: %n", ("files", Problem.BAD_CHARACTER)),
        ("../%A/%D", "%t", ("folder", Problem.BAD_FOLDER)),
        ("%A/./%D", "%t", ("folder", Problem.BAD_FOLDER)),
        ("%A//%D", "%t", ("folder", Problem.BAD_FOLDER)),
        ("/%A/%D", "%t", ("folder", Problem.BAD_FOLDER)),
        (".music/%A/%D", "%t", ("folder", Problem.BAD_FOLDER)),
    ],
)
def test_patterns_that_cant_work(folder, files, expected):
    assert problem_with(custom(folder, files)) == expected


def test_only_a_chosen_custom_pattern_has_to_work():
    assert problem_with(NamingSettings(folder="%Q")) is None


def test_the_preview():
    assert examples(NamingSettings()) == {
        "album": "Ida Vance/Paper Moons (2014)/01. First Light.flac",
        "several_discs": "Oren Vale/Night Ferry (2009)/Disc 2/01. Lanterns.flac",
        "compilation": "Various Artists/Harbour Songs (2016)/"
        "01. Sable & Finch - Low Season.flac",
    }
