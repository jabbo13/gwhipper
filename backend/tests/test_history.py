"""The history of rips."""

import shutil
from pathlib import Path

import pytest
from mutagen.flac import FLAC

from gwhipper.rips.history import Entry, find
from gwhipper.rips.model import RipState
from tests.conftest import Box

F, X = RipState.FINISHED, RipState.FAILED
ENTRIES = [
    Entry(1, F, "Homogenic", "Björk"),
    Entry(2, X, "Homogenic", "Björk"),
    Entry(3, F, "You\u2019ve Had Enough", "R.E.M."),
    Entry(4, F, "!!!", "!!!"),
]


@pytest.mark.parametrize(
    ("words", "result", "expected"),
    [
        ("", None, [1, 2, 3, 4]),
        ("bjork", None, [1, 2]),
        ("BJÖRK homo", F, [1]),
        ("youve", None, [3]),
        ("you've enough", None, [3]),
        ("r.e.m", None, [3]),
        ("rem", None, [3]),
        ("!!!", None, [4]),
        ("100%_", None, []),
        ("", X, [2]),
    ],
)
def test_finding(words, result, expected):
    assert [entry.id for entry in find(ENTRIES, words, result)] == expected


def ripped(box: Box, kind: str = "one_match", state: str = "finished") -> dict:
    box.insert(kind)
    assert box.rip(already_have=True) == 204, box.reason
    rip = box.state(state)
    box.until(lambda: not box.app.state.manager.slot(box.drive()["id"]).busy)
    return rip


def history(box: Box, **asked) -> dict:
    return box.client.get("/api/history", params=asked).json()


def states(box: Box, **asked) -> list[str]:
    return [rip["state"] for rip in history(box, **asked)["rips"]]


def remove(box: Box, rip_id: int | None = None) -> int:
    path = "/api/history" + (f"/{rip_id}" if rip_id else "")
    return box.client.delete(path).status_code


def test_every_rip_that_ended_is_listed(box):
    assert history(box) == {"rips": [], "matching": 0, "removable": 0, "waiting": 0}
    first = ripped(box)
    second = ripped(box, "scratched", "failed")
    box.until(lambda: box.failed)
    found = history(box)
    assert [rip["id"] for rip in found["rips"]] == [second["id"], first["id"]]
    assert (found["matching"], found["removable"], found["waiting"]) == (2, 1, 1)
    assert [rip["waiting"] for rip in found["rips"]] == [True, False]
    assert states(box, result="failed") == ["failed"]
    assert states(box, words=first["title"].upper()) == ["finished"]
    assert history(box, limit=1)["matching"] == 2 and len(states(box, limit=1)) == 1
    # A deleted one is still in the history.
    assert box.client.delete(f"/api/rips/{second['id']}").status_code == 204
    assert states(box) == ["deleted", "finished"]
    assert history(box)["waiting"] == 0
    details = box.get(f"history/{second['id']}")
    assert details["folder"] is None and not details["has_tracks"]


def test_a_running_rip_is_not_history_yet(make):
    box = make(0.3)
    box.set_up()
    box.insert("one_match")
    assert box.rip() == 204
    rip = box.state("ripping")
    assert history(box)["matching"] == 0
    assert box.client.get(f"/api/history/{rip['id']}").status_code == 404
    assert remove(box, rip["id"]) == 409
    assert remove(box) == 204 and box.drive()["rip"]["state"] == "ripping"
    assert box.post(f"rips/{rip['id']}/cancel") == 204
    assert states(box) == ["canceled"]


def test_the_log_outlasts_the_files(box):
    rip = ripped(box)
    details = box.get(f"history/{rip['id']}")
    assert details["log"].startswith("Log created by: a pretend whipper")
    assert details["has_tracks"] and details["minutes"] == 1
    assert details["no_cover"] is False
    track = f"/api/rips/{rip['id']}/tracks/1"
    # Another disc is in the drive now, so its card has moved on.
    box.insert("several")
    assert box.client.get(track).status_code == 200
    shutil.rmtree(details["folder"])
    details = box.get(f"history/{rip['id']}")
    assert not details["has_tracks"] and details["log"]
    assert box.client.get(track).status_code == 404


def test_a_failed_rip_can_be_kept_and_then_removed(box):
    rip = ripped(box, "scratched", "failed")
    box.until(lambda: box.failed)
    assert remove(box, rip["id"]) == 409  # it still needs a decision
    assert box.post(f"rips/{rip['id']}/keep") == 204
    details = box.get(f"history/{rip['id']}")
    assert details["rip"]["state"] == "kept" and details["has_tracks"]
    assert remove(box, rip["id"]) == 204
    assert states(box) == [] and remove(box, rip["id"]) == 409
    assert box.files("finished")  # the music stays


def test_clearing_the_history(box):
    finished = ripped(box)
    waiting = ripped(box, "scratched", "failed")
    box.until(lambda: box.failed)
    before = box.files("finished"), box.files("failed")
    assert remove(box) == 204
    assert [r["id"] for r in history(box)["rips"]] == [waiting["id"]]
    assert (box.files("finished"), box.files("failed")) == before
    assert len(box.failed) == 1
    rows = box.database.rows("SELECT rip_id FROM rip_logs")
    assert finished["id"] not in [row["rip_id"] for row in rows]


def test_removing_a_rip_that_is_on_a_card(box):
    rip = ripped(box)
    assert remove(box, rip["id"]) == 204
    assert box.drive()["rip"] is None and box.files("finished")


def test_missing_cover_art_is_noted(box, monkeypatch):
    for option, missing in (("embed", False), ("file", False), ("off", False)):
        usual = box.get("settings")["ripping"]["options"]
        box.insert("one_match")
        options = usual | {"cover_art": option}
        assert box.rip(already_have=True, options=options) == 204
        rip = box.state("finished")
        assert box.get(f"history/{rip['id']}")["no_cover"] is missing

    async def none(*_):
        return None

    monkeypatch.setattr(box.app.state.manager, "_find_cover", none)
    monkeypatch.setattr("gwhipper.rips.manager.has_cover", lambda _: False)
    assert box.get(f"history/{ripped(box)['id']}")["no_cover"] is True


@pytest.mark.parametrize(
    ("option", "file", "inside"),
    [("complete", True, True), ("file", True, False), ("embed", False, True)],
)
def test_a_cover_from_the_release_group(box, monkeypatch, option, file, inside):
    """whipper only looks for the release's own cover."""
    asked = []

    async def find(release_id, group):
        asked.append((release_id, group))
        return b"\xff\xd8\xff from the group"

    monkeypatch.setattr(box.app.state.manager, "_find_cover", find)
    disc = box.insert("several")
    bare = next(r for r in disc["releases"] if r["countries"] == ["United States"])
    options = box.get("settings")["ripping"]["options"] | {"cover_art": option}
    assert box.rip(release_id=bare["id"], options=options) == 204
    rip = box.state("finished")
    assert asked == [(bare["id"], bare["group"])] and bare["group"]
    assert rip["release_group"] == bare["group"]
    details = box.get(f"history/{rip['id']}")
    assert details["no_cover"] is False
    folder = Path(details["folder"])
    assert (folder / "cover.jpg").is_file() is file
    pictures = [FLAC(path).pictures for path in folder.glob("*.flac")]
    assert pictures and all(bool(found) is inside for found in pictures)


def test_no_cover_is_looked_for_if_there_is_one_or_nobody_wants_it(box, monkeypatch):
    async def find(*_):
        raise AssertionError

    monkeypatch.setattr(box.app.state.manager, "_find_cover", find)
    ripped(box)
    disc = box.insert("several")
    bare = next(r for r in disc["releases"] if r["countries"] == ["United States"])
    options = box.get("settings")["ripping"]["options"] | {"cover_art": "off"}
    assert box.rip(release_id=bare["id"], options=options) == 204
    assert box.get(f"history/{box.state('finished')['id']}")["no_cover"] is False


def test_a_pending_rip_that_someone_moved_can_be_removed(box):
    box.insert("unknown")
    body = {"details": {"album": "Tapes", "artist": "Marlow"}}
    assert box.rip(**body) == 204, box.reason
    rip = box.state("pending")
    assert history(box)["rips"][0]["waiting"] and remove(box, rip["id"]) == 409
    shutil.rmtree(box.get(f"history/{rip['id']}")["folder"])
    assert not history(box)["rips"][0]["waiting"]
    assert remove(box, rip["id"]) == 204


def test_the_history_needs_sign_in(tmp_path):
    from fastapi.testclient import TestClient

    from gwhipper.api.app import create_app
    from gwhipper.config import Config
    from gwhipper.database import Database

    config = Config(simulated_drives=1, data_dir=tmp_path, output_dir=tmp_path / "o")
    database = Database(tmp_path / "gwhipper.db")
    with TestClient(create_app(config, database), base_url="http://localhost") as page:
        assert page.get("/api/history").status_code == 401
        assert page.get("/api/history/1").status_code == 401
        assert page.delete("/api/history").status_code == 401
    database.close()
