import configparser
import time

import pytest

from gwhipper.rips.model import TrackState
from gwhipper.settings import CoverArt, RipOptions
from gwhipper.whipper.analysis import read_result
from gwhipper.whipper.command import Analyzed, Order, arguments, write_settings
from gwhipper.whipper.log import read_log
from gwhipper.whipper.output import Progress


def order(**changes):
    return Order(
        **{
            "device": "/dev/sr1",
            "read_offset": -102,
            "release_id": "abc",
            "options": RipOptions(),
            "allow_cdr": False,
            **changes,
        }
    )


def test_the_usual_options():
    assert arguments(order()) == [
        "--eject=never",
        "--drive-auto-close=no",
        "cd",
        "--device=/dev/sr1",
        "rip",
        "--offset=-102",
        "--max-retries=5",
        "--release-id=abc",
        "--track-template=album/%t. %n",
        "--disc-template=album/%A - %d",
        "--cover-art=complete",
    ]


def test_changed_options():
    options = RipOptions(max_retries=0, keep_going=True, cover_art=CoverArt.OFF)
    words = arguments(order(options=options, allow_cdr=True))
    assert {"--max-retries=0", "--keep-going", "--cdr"} <= set(words)
    assert not any("cover-art" in word for word in words)


def test_an_unknown_disc_never_gets_a_release():
    words = arguments(order(release_id=None))
    assert "--unknown" in words and "--release-id=none" in words
    assert not any("cover-art" in word for word in words)


def test_whippers_settings_file(tmp_path):
    for choice in (True, False):
        write_settings(tmp_path, order(windows_names=choice))
        text = (tmp_path / "whipper" / "whipper.conf").read_text()
        assert text == f"[main]\npath_filter_vfat = {choice}\n\n"


def test_whipper_is_told_about_the_audio_cache(tmp_path):
    for answer in (True, False):
        drive = Analyzed("ACME ", "100% CD", " 1.0", answer)
        write_settings(tmp_path, order(drive=drive))
        parser = configparser.ConfigParser(inline_comment_prefixes=";")
        parser.read(tmp_path / "whipper" / "whipper.conf")
        found = dict(parser["drive:gwhipper"])
        assert found == {
            "vendor": "ACME",
            "model": "100% CD",
            "release": "1.0",
            "defeats_cache": str(answer),
        }


def test_reading_what_an_analysis_found(tmp_path):
    assert read_result(tmp_path) is None
    file = tmp_path / "whipper" / "whipper.conf"
    file.parent.mkdir()
    # In the form that whipper saves it.
    drive = "[drive:ACME%3A100%25]\nvendor = ACME\nmodel = 100%\nrelease = 1\n"
    for text, result in (
        (drive, None),
        (drive + "defeats_cache = True\n", True),
        (drive + "defeats_cache = False\n", False),
        (drive + "defeats_cache = perhaps\n", None),
        ("nonsense", None),
    ):
        file.write_text(text)
        assert read_result(tmp_path) is result


# Messages in the exact form that whipper prints them.
LOG = "INFO:whipper.command.cd:"


def test_progress_through_a_track():
    progress = Progress()
    progress.feed("out", "Reading TOC  40 %\r\nMatching rel")
    assert not progress.looked_up
    progress.feed("out", "eases:\n")
    assert progress.looked_up and progress.current is None
    progress.feed("log", f"{LOG}ripping track 3 of 12: 03. A 50 % song.flac\n")
    assert progress.current == 3 and progress.fraction == 0
    assert progress.files == {3: "03. A 50 % song.flac"}
    progress.feed("out", "Reading track 3 of 12 (1 of 9) ...  50 %      \r")
    assert progress.fraction == 0.24
    progress.feed("out", "Verifying track 3 of 12 (3 of 9) ...  50 %\r")
    assert progress.fraction == 0.72
    progress.feed("log", f"{LOG}ripping track 3 of 12 (try 2): 03. A.flac\n")
    progress.feed("out", "Reading track 3 of 12 (try 2) (1 of 9) ...  10 %\r")
    assert (progress.attempt, progress.fraction) == (2, 0.048)
    progress.feed("log", f"{LOG}CRCs match for track 3\n")
    assert progress.tracks == {3: TrackState.RIPPED} and progress.current is None


def test_problems():
    progress = Progress()
    progress.feed("log", "CRITICAL:x:giving up on track 4 after 5 times\n")
    assert progress.tracks == {4: TrackState.FAILED}
    progress.feed("out", "CRCs did not match for track 5\n")
    assert progress.reads_differ and progress.tracks[5] is TrackState.FAILED
    message = "CRITICAL:x:inserted disc seems to be a CD-R, --cdr not passed\n"
    progress.feed("log", message)
    assert progress.is_cdr
    assert len(progress.messages) == 3


def test_the_line_that_whipper_keeps_rewriting():
    progress = Progress()
    progress.feed("out", "Reading track 1 of 2 (1 of 9) ...  40 %\r")
    assert progress.now == "Reading track 1 of 2 (1 of 9) ...  40 %"
    assert not progress.messages
    progress.feed("log", "INFO:x:CRCs match for track 1\n")
    assert progress.now == "" and len(progress.messages) == 1


def test_messages_cant_grow_without_end():
    progress = Progress()
    for _ in range(600):
        progress.feed("log", "x" * 5000 + "\n")
    assert len(progress.messages) == 500 and len(progress.messages[0]) == 500


@pytest.mark.parametrize(
    "words",
    [
        "inserted disc seems to be a CD-R, --cdr not passed",
        "CRITICAL:whipper.command.cd:inserted disc seems to be a CD-R",
        "unable to retrieve disc metadata, --unknown not passed",
        "giving up on track 1 after 5 times",
        "CRCs match for track 1",
        "CRCs did not match for track 1",
        "ripping track 1 of 9: 01. A.flac",
        "Matching releases:",
        "Reading track 1 of 9 (1 of 9) ...  50 %",
        f"Reading track {'9' * 5000} of 9 50 %",
    ],
)
def test_a_title_cant_pose_as_a_message(words):
    """whipper prints the names of releases among its messages."""
    progress = Progress()
    progress.feed("log", f"{LOG}ripping track 3 of 9: 03. A.flac\n")
    progress.looked_up = False
    progress.feed("out", f"Title    : {words}\nArtist   : {words}\n")
    progress.feed("log", f"WARNING:x:title 0: '{words}' and title 1: '{words}'\n")
    assert progress.tracks == {3: TrackState.RIPPING} and progress.current == 3
    assert progress.fraction == 0 and progress.files == {3: "03. A.flac"}
    assert not (progress.is_cdr or progress.no_details or progress.reads_differ)
    assert not progress.looked_up


def test_long_titles_take_no_time():
    began = time.perf_counter()
    for start in ("Title : ", "", "Reading track 1 of 9", LOG):
        for part in ("Reading track 1 of 9", "1", "1 ", "ripping track 1 of 1: "):
            progress = Progress()
            text = start + part * (100_000 // len(part))
            for at in range(0, len(text), 4096):
                progress.feed("out", text[at : at + 4096])
            progress.feed("out", "\n")
    assert time.perf_counter() - began < 2


# Based on the example log in whipper's own tests.
WHIPPER_LOG = """\
Log created by: whipper 0.10.1 (internal logger)
Log creation date: 2026-10-26T14:25:02Z

CD metadata:
  Release:
    Artist: Example - Symbol - Artist
    Title: 'Album With: - Dashes'

Tracks:
  1:
    Filename: ./album/A - B/01. Sean & Ziggy - Three Little Birds.flac
    Pre-emphasis:
    AccurateRip v1:
      Result: Found, exact match
      Confidence: 14
    AccurateRip v2:
      Result: Found, NO exact match
    Status: Copy OK

  2:
    AccurateRip v1:
      Result: Found, NO exact match
    AccurateRip v2:
      Result: Track not present in AccurateRip database
    Status: Copy OK

  3:
    AccurateRip v1:
      Result: Track not present in AccurateRip database
    AccurateRip v2: {}
    Status: Track not ripped (skipped)

  4:
    AccurateRip v1:
      Result: Track not present in AccurateRip database
    AccurateRip v2:
      Result: Track not present in AccurateRip database
    Status: Copy OK

Conclusive status report:
  EOF: End of status report

SHA-256 hash: 2B176D8C722989B25459160E335E5CC0C1A6813C9DA69F869B625FBF737C475E
"""


def test_reading_whippers_log(tmp_path):
    album = tmp_path / "album" / "A - B"
    album.mkdir(parents=True)
    assert read_log(tmp_path) is None
    (album / "A - B.log").write_text(WHIPPER_LOG, encoding="utf-8")
    assert read_log(tmp_path) == {
        1: TrackState.ACCURATE,
        2: TrackState.NO_MATCH,
        3: TrackState.FAILED,
        4: TrackState.NOT_IN_DATABASE,
    }
    (album / "A - B.log").write_text("Tracks: 5", encoding="utf-8")
    assert read_log(tmp_path) is None
