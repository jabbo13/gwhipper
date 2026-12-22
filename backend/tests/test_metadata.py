import asyncio
from itertools import pairwise

import httpx
import pytest

from gwhipper.discs.toc import Toc, TocTrack
from gwhipper.metadata import musicbrainz as musicbrainz_module
from gwhipper.metadata.covers import Covers
from gwhipper.metadata.musicbrainz import LookupFailed, MusicBrainz

# A real CD on MusicBrainz, and its real disc ID.
DISC_ID = "Mj48G109whzEmAbPBoGvd4KyCS4-"
OFFSETS = [150, 14087, 31615, 47885, 66977, 93082, 112680, 128480, 154430, 173202]
OFFSETS += [195092]
END = 220595


def toc(*extra: TocTrack, end: int = END - 150) -> Toc:
    return Toc((*(TocTrack(o - 150) for o in OFFSETS), *extra), end)


def test_the_disc_id_matches_musicbrainz():
    assert toc().disc_id == DISC_ID
    assert toc().track_seconds[0] == 186 and len(toc().track_seconds) == 11


def test_a_data_track_at_the_end_is_left_out():
    data = TocTrack(END - 150 + 11400, audio=False)
    mixed = toc(data, end=300_000)
    assert mixed.disc_id == DISC_ID
    assert mixed.track_seconds == toc().track_seconds


def release(**changes):
    credit = [
        {"name": "One", "joinphrase": " & "},
        {"name": "Two", "joinphrase": ""},
    ]
    other = {"position": 1, "discs": [{"id": "other"}], "tracks": []}
    ours = {
        "position": 2,
        "discs": [{"id": "x"}, {"id": DISC_ID}],
        "tracks": [
            {"title": "Song", "artist-credit": [{"name": "Guest"}]},
            {"title": "Song 2"},
        ],
    }
    return {
        "id": "abc",
        "title": "Album",
        "artist-credit": credit,
        "date": "1993",
        "country": "GB",
        "release-events": [{"area": {"name": "United Kingdom"}}, {"area": None}],
        "label-info": [{"catalog-number": "C1", "label": {"name": "L"}}, {}],
        "barcode": None,
        "packaging": "Digipak",
        "media": [other, ours],
        **changes,
    }


def ask(reply, monkeypatch, fast=True):
    if fast:
        monkeypatch.setattr(musicbrainz_module, "_SECONDS_BETWEEN", 0)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await MusicBrainz(client).look_up(DISC_ID)

    return asyncio.run(scenario())


def test_reading_a_release(monkeypatch):
    def reply(request):
        assert DISC_ID in str(request.url)
        return httpx.Response(200, json={"releases": [release()]})

    (found,) = ask(reply, monkeypatch)
    assert (found.title, found.artist) == ("Album", "One & Two")
    assert (found.disc_number, found.disc_total) == (2, 2)
    assert found.countries == ("United Kingdom",) and found.labels == ("L",)
    assert found.catalog_numbers == ("C1",) and found.barcode == ""
    assert [t.artist for t in found.tracks] == ["Guest", "One & Two"]


def test_no_match_is_not_an_error(monkeypatch):
    assert ask(lambda _: httpx.Response(404), monkeypatch) == []
    stub = {"id": DISC_ID, "title": "A CD stub"}
    assert ask(lambda _: httpx.Response(200, json=stub), monkeypatch) == []


@pytest.mark.parametrize(
    "reply",
    [
        lambda _: httpx.Response(500),
        lambda _: httpx.Response(200, text="<html>"),
        lambda _: httpx.Response(200, json=[]),
        lambda _: httpx.Response(200, json={"releases": [{"media": 1}]}),
    ],
)
def test_strange_answers_count_as_unreachable(reply, monkeypatch):
    with pytest.raises(LookupFailed):
        ask(reply, monkeypatch)


def test_a_busy_musicbrainz_is_asked_again(monkeypatch):
    monkeypatch.setattr("gwhipper.metadata.musicbrainz._WAITS", (0, 0, 0, 0, 0))
    answers = [httpx.Response(503)] * 5 + [httpx.Response(404)]
    assert ask(lambda _: answers.pop(0), monkeypatch) == []

    asked = []

    def always_busy(_):
        asked.append(1)
        return httpx.Response(503)

    with pytest.raises(LookupFailed):
        ask(always_busy, monkeypatch)
    assert len(asked) == 6


def test_no_connection(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("no")

    with pytest.raises(LookupFailed):
        ask(refuse, monkeypatch)


def test_requests_are_spaced_out(monkeypatch):
    monkeypatch.setattr(musicbrainz_module, "_SECONDS_BETWEEN", 0.1)
    times = []

    def reply(_):
        times.append(asyncio.get_running_loop().time())
        return httpx.Response(404)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            service = MusicBrainz(client)
            await asyncio.gather(*(service.look_up("x") for _ in range(4)))

    asyncio.run(scenario())
    gaps = [b - a for a, b in pairwise(times)]
    assert len(gaps) == 3 and min(gaps) > 0.08


def test_covers_are_kept_and_checked(tmp_path):
    asked = []
    good, page = "0" * 8 + "-0000-0000-0000-" + "0" * 12, "1" * 8
    page += "-0000-0000-0000-" + "0" * 12

    def reply(request):
        asked.append(str(request.url))
        body = b"\xff\xd8\xff picture" if good in str(request.url) else b"<html>"
        return httpx.Response(200, content=body)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            covers = Covers(client, tmp_path / "covers")
            assert await covers.get(good) == b"\xff\xd8\xff picture"
            assert await covers.get(good) == b"\xff\xd8\xff picture"
            assert await covers.get(page) is None
            assert await covers.get("../../secret") is None

    asyncio.run(scenario())
    assert len(asked) == 2


def test_details_that_names_are_made_of():
    credit = [
        {"name": "The Ones", "joinphrase": " & ", "artist": {"sort-name": "Ones, The"}},
        {"name": "Two", "joinphrase": ""},
    ]
    group = {"primary-type": "Album", "secondary-types": ["Live"]}
    data = release(**{"artist-credit": credit, "release-group": group})
    found = musicbrainz_module.read_release(data, DISC_ID)
    assert (found.sort_artist, found.kind) == ("Ones, The & Two", "Live")
    assert not found.various
    everyone = {"id": "89ad4ac3-39f7-470e-963a-56509c546377"}
    credit = [{"name": "Various Artists", "artist": everyone}]
    data = release(**{"artist-credit": credit, "release-group": None})
    found = musicbrainz_module.read_release(data, DISC_ID)
    assert found.various and found.kind == ""
