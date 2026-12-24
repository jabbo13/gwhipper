import asyncio
import os
from itertools import pairwise
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from gwhipper.discs.toc import Toc, TocTrack
from gwhipper.metadata import covers as covers_module
from gwhipper.metadata import musicbrainz as musicbrainz_module
from gwhipper.metadata.covers import Covers
from gwhipper.metadata.musicbrainz import LookupFailed, MusicBrainz

# A real CD on MusicBrainz, and its real disc ID.
JPEG = b"\xff\xd8\xff"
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
        "release-events": [
            {"area": {"name": "United Kingdom", "iso-3166-1-codes": ["GB"]}},
            {"area": None},
        ],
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
    assert found.country_codes == ("GB",)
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


def test_a_release_without_a_cover_borrows_one(tmp_path):
    release, group, own, bare = (
        f"{n}" * 8 + "-0000-0000-0000-" + "0" * 12 for n in "1234"
    )
    busy = "5" * 8 + "-0000-0000-0000-" + "0" * 12
    asked = []

    def reply(request):
        _, kind, name, _ = request.url.path.split("/")
        asked.append(f"{kind}/{name[0]}")
        if name == busy:
            return httpx.Response(503)
        if name == own or (kind, name) == ("release-group", group):
            return httpx.Response(200, content=JPEG + name.encode())
        return httpx.Response(404)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            covers = Covers(client, tmp_path / "covers")
            assert await covers.borrowed(release, group) == JPEG + group.encode()
            assert await covers.borrowed(release, group) == JPEG + group.encode()
            assert asked == ["release/1", "release-group/2"]
            # It has its own, it isn't certain yet, or there is nothing to borrow.
            assert await covers.borrowed(own, group) is None
            assert await covers.borrowed(busy, group) is None
            assert await covers.borrowed(release, bare) is None
            assert await covers.borrowed(release, "../../secret") is None

            asked.clear()
            assert await covers.for_files(own, group) == JPEG + own.encode()
            assert asked == ["release/3"]
            assert await covers.for_files(release, group) == JPEG + group.encode()
            assert await covers.for_files(release, bare) is None
            assert await covers.for_files(release, "") is None
            assert await covers.for_files(busy, group) is None

    asyncio.run(scenario())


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


def test_the_page_for_adding_a_disc_id():
    address = urlsplit(toc().attach_address)
    assert (address.netloc, address.path) == ("musicbrainz.org", "/cdtoc/attach")
    values = {name: value for name, (value,) in parse_qs(address.query).items()}
    assert values["id"] == DISC_ID and values["tracks"] == "11"
    assert values["toc"] == " ".join(map(str, [1, 11, END, *OFFSETS]))


def use(answer, call, monkeypatch):
    """What a call returns, and the requests it made."""
    monkeypatch.setattr(musicbrainz_module, "_SECONDS_BETWEEN", 0)
    asked = []

    def reply(request):
        asked.append(dict(request.url.params) | {"path": request.url.path})
        return answer(request)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await call(MusicBrainz(client))

    return asyncio.run(scenario()), asked


def listed(id, *media):
    """A release in a list of search results."""
    media = [{"track-count": count, "format": kind} for count, kind in media]
    return {"id": id, "title": "Album", "artist-credit": [], "media": media}


def test_searching_by_name(monkeypatch):
    releases = [
        listed("other", (12, "CD")),
        listed("vinyl", (11, '12" Vinyl')),
        listed("box", (11, "CD"), (9, "CD"), (11, "CD")),
        listed("empty"),
    ]

    def answer(request):
        some = "OR" in request.url.params["query"]
        return httpx.Response(200, json={"releases": releases if some else []})

    found, asked = use(
        answer,
        lambda service: service.search("", "AC/DC", 'Who (made) "who"? &', 11),
        monkeypatch,
    )
    assert [(r.id, r.disc_number, r.fits) for r in found] == [
        ("box", 1, True),
        ("box", 3, True),
        ("vinyl", 1, True),
        ("other", 1, False),
    ]
    assert found[0].disc_total == 3 and found[3].track_count == 12
    title = r"release:(who AND \(made\) AND \"who\"\?)"
    assert asked[0]["query"] == rf"artist:(ac\/dc) AND {title}"
    # Only if nothing has every word, any of them will do.
    assert len(asked) == 2 and asked[0]["path"] == "/ws/2/release"


def test_searching_by_barcode(monkeypatch):
    found, asked = use(
        lambda _: httpx.Response(200, json={"releases": []}),
        lambda service: service.search("0 7206-4244252 4", "", "", 11),
        monkeypatch,
    )
    assert found == [] and len(asked) == 1
    assert asked[0]["query"] == "barcode:(0720642442524 OR 720642442524)"
    nothing = lambda service: service.search(" ", "&", "", 11)  # noqa: E731
    assert use(lambda _: 1 / 0, nothing, monkeypatch) == ([], [])


RELEASE_ID = "0" * 8 + "-0000-4000-8000-" + "0" * 12


def test_a_release_with_everything_for_the_tags(monkeypatch):
    def person(kind, name):
        return {"type-id": kind, "artist": {"id": name, "name": name}}

    work = {
        "id": "work",
        "relations": [
            person("d59d99ea-23d4-4a80-b066-edca32ee158f", "Composer"),
            person("3e48faba-ec01-47fd-8e89-30e81161661c", "Lyricist"),
        ],
    }
    relations = [
        {"type-id": "a3005666-a872-32c3-ad06-98af558e99b0", "work": work},
        person("0fdbe3c6-7700-4a31-ae54-b53f06ae1cfa", "Singer"),
        person("59054b12-01ac-43ee-a618-285fd397e461", "Player"),
    ]
    track = {
        "id": "track",
        "title": "Song",
        "artist-credit": [{"name": "One", "artist": {"id": "one"}}],
        "recording": {"id": "recording", "relations": relations},
    }
    disc = {"position": 2, "track-count": 1, "tracks": [track]}
    data = release(**{"id": RELEASE_ID, "release-group": {"id": "group"}})
    data["media"] = [{"position": 1, "tracks": []}, disc]
    found, asked = use(
        lambda _: httpx.Response(200, json=data),
        lambda service: service.release(RELEASE_ID, 2),
        monkeypatch,
    )
    assert found.disc_number == 2 and found.disc_total == 2
    assert found.tags["MUSICBRAINZ_RELEASEGROUPID"] == ("group",)
    assert found.tracks[0].tags == {
        "MUSICBRAINZ_RELEASETRACKID": ("track",),
        "MUSICBRAINZ_TRACKID": ("recording",),
        "MUSICBRAINZ_ARTISTID": ("one",),
        "MUSICBRAINZ_WORKID": ("work",),
        "COMPOSER": ("Composer",),
        "PERFORMER": ("Player", "Singer"),
    }
    assert asked[0]["path"] == f"/ws/2/release/{RELEASE_ID}"
    assert "work-level-rels" in asked[0]["inc"]


def test_only_a_real_release_id_is_asked_for(monkeypatch):
    for made_up in ("../artist/x", "", RELEASE_ID + "?x"):
        call = lambda service, made_up=made_up: service.release(made_up, 1)  # noqa: E731
        assert use(lambda _: 1 / 0, call, monkeypatch) == (None, [])


def test_names_have_a_longest_length(monkeypatch):
    """Anyone can edit MusicBrainz."""
    monkeypatch.setattr(musicbrainz_module, "_SECONDS_BETWEEN", 0)
    long = release(title="x" * 100_000)
    long["media"][1]["tracks"][0]["title"] = "y" * 100_000

    async def scenario():
        transport = httpx.MockTransport(
            lambda _: httpx.Response(200, json={"releases": [long]})
        )
        async with httpx.AsyncClient(transport=transport) as client:
            return await MusicBrainz(client).look_up(DISC_ID)

    [found] = asyncio.run(scenario())
    assert found.title == "x" * 1000 and found.tracks[0].title == "y" * 1000


def test_saved_covers_have_a_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(covers_module, "_MOST_SAVED", 1000)
    image = b"\xff\xd8\xff" + b"x" * 397  # two fit
    ids = [f"{n:08d}-0000-0000-0000-000000000000" for n in range(5)]

    async def scenario():
        transport = httpx.MockTransport(lambda _: httpx.Response(200, content=image))
        async with httpx.AsyncClient(transport=transport) as client:
            covers = Covers(client, tmp_path)
            for number, release_id in enumerate(ids):
                assert await covers.get(release_id) == image
                saved = tmp_path / f"{release_id}.jpg"
                os.utime(saved, (number + 1, number + 1))

    asyncio.run(scenario())
    assert sorted(p.stem for p in tmp_path.iterdir()) == ids[-2:]


GROUP_ID = "1" * 8 + "-0000-4000-8000-" + "0" * 12


def test_the_other_releases_of_an_album(monkeypatch):
    releases = [
        listed("cd", (13, "CD")),
        listed("unsaid", (13, None)),
        listed("download", (13, "Digital Media")),
        listed("vinyl", (13, '12" Vinyl')),
        listed("longer", (15, "CD")),
        listed("with a film", (13, "HDCD"), (13, "DVD-Video")),
        # Both of its CDs could be the one in the drive.
        listed("two", (13, "CD"), (13, "CD")),
    ]
    found, asked = use(
        lambda _: httpx.Response(200, json={"releases": releases}),
        lambda service: service.others(GROUP_ID, 13),
        monkeypatch,
    )
    assert [(r.id, r.disc_number) for r in found] == [
        ("cd", 1),
        ("unsaid", 1),
        ("with a film", 1),
        ("two", 1),
        ("two", 2),
    ]
    assert asked == [
        {
            "path": "/ws/2/release",
            "release-group": GROUP_ID,
            "inc": "artist-credits labels media release-groups",
            "limit": "100",
            "fmt": "json",
        }
    ]


def test_an_album_with_very_many_releases(monkeypatch):
    def answer(request):
        first = int(request.url.params.get("offset", 0))
        kinds = ["Vinyl"] * 100 + ["CD"] * 30
        page = [listed(str(n), (13, kinds[n])) for n in range(130)][first:][:100]
        return httpx.Response(200, json={"releases": page, "release-count": 130})

    found, asked = use(
        answer, lambda service: service.others(GROUP_ID, 13), monkeypatch
    )
    assert len(found) == 30 and len(asked) == 2


def test_only_a_real_release_group_is_asked_for(monkeypatch):
    for made_up in ("../artist/x", "", GROUP_ID + "?x"):
        call = lambda service, made_up=made_up: service.others(made_up, 1)  # noqa: E731
        assert use(lambda _: 1 / 0, call, monkeypatch) == ([], [])


def test_a_strange_list_of_other_releases(monkeypatch):
    with pytest.raises(LookupFailed):
        use(
            lambda _: httpx.Response(200, json={"releases": [{"media": 1}]}),
            lambda service: service.others(GROUP_ID, 1),
            monkeypatch,
        )


def test_a_release_knows_its_group(monkeypatch):
    data = release(**{"release-group": {"id": GROUP_ID}})
    answer = httpx.Response(200, json={"releases": [data]})
    [found] = ask(lambda _: answer, monkeypatch)
    assert found.group == GROUP_ID
