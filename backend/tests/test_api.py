import asyncio
import json
import re

import pytest
from fastapi.testclient import TestClient

from gwhipper.__main__ import main
from gwhipper.api import app as app_module
from gwhipper.api.app import create_app
from gwhipper.api.protection import is_local_name, who
from gwhipper.config import BadSetting, Config
from gwhipper.database import Database
from gwhipper.metadata.musicbrainz import USER_AGENT

GOOD = "correct horse battery"


@pytest.fixture
def make():
    opened = []

    def build(**settings):
        database = Database(":memory:")
        app = create_app(Config(simulated_drives=3, **settings), database)
        client = TestClient(app, base_url="http://gwhipper.local:8080")
        client.__enter__()
        opened.append((client, database))
        client.portal.call(app.state.monitor.refresh)
        return client

    yield build
    for client, database in opened:
        client.__exit__(None, None, None)
        database.close()


@pytest.fixture
def client(make):
    client = make()
    code = client.app.state.auth.setup_code
    reply = client.post("/api/setup", json={"code": code, "password": GOOD})
    assert reply.status_code == 204
    return client


def test_everything_private_needs_sign_in(make):
    client = make()
    private = [
        ("GET", "/api/drives"),
        ("PUT", "/api/drives/x"),
        ("DELETE", "/api/drives/x"),
        ("GET", "/api/events"),
        ("POST", "/api/password"),
        ("GET", "/api/rips/1/tracks/1"),
        ("PUT", "/api/appearance"),
        ("POST", "/api/sign-out"),
        ("POST", "/api/simulation/SIM0000/open"),
    ]
    for method, path in private:
        assert client.request(method, path, json={}).status_code == 401, path


def test_every_address_is_either_known_to_be_open_or_private(make):
    """A new address must be protected, or added here on purpose."""
    open_to_all = {"/api/health", "/api/status", "/api/setup", "/api/sign-in"}
    client = make()

    def paths(routes):
        for route in routes:
            nested = getattr(route, "routes", None)
            original = getattr(route, "original_router", None)
            if original is not None:
                yield from paths(original.routes)
            elif nested:
                yield from paths(nested)
            elif hasattr(route, "methods"):
                yield route

    found = list(paths(client.app.routes))
    assert len(found) >= 11
    for route in found:
        if route.path in open_to_all:
            continue
        path = route.path.replace("{serial}", "x").replace("{action}", "open")
        path = path.replace("{drive_id}", "x")
        for method in route.methods - {"HEAD"}:
            assert client.request(method, path, json={}).status_code == 401, path


def test_cookie_is_locked_down(client):
    reply = client.post("/api/sign-in", json={"password": GOOD})
    cookie = reply.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "secure" not in cookie
    reply = client.post(
        "/api/sign-in", json={"password": GOOD}, headers={"x-forwarded-proto": "https"}
    )
    assert "secure" in reply.headers["set-cookie"].lower()


def test_requests_from_other_sites_are_refused(client):
    for headers in (
        {"origin": "http://evil.example"},
        {"origin": "null"},
        {"sec-fetch-site": "cross-site"},
        {"sec-fetch-site": "same-site"},
    ):
        assert client.post("/api/sign-out", headers=headers).status_code == 403
    fine = {"origin": "http://gwhipper.local:8080"}
    assert client.post("/api/sign-out", headers=fine).status_code == 204


def test_wrong_passwords_lead_to_a_wait(client):
    for _ in range(5):
        assert client.post("/api/sign-in", json={"password": "x"}).status_code == 403
    reply = client.post("/api/sign-in", json={"password": GOOD})
    assert reply.status_code == 429 and int(reply.headers["retry-after"]) > 0


def test_security_headers_are_always_sent(client):
    for path in ("/api/status", "/api/nothing-here"):
        headers = client.get(path).headers
        assert "default-src 'self'" in headers["content-security-policy"]
        assert headers["x-frame-options"] == "DENY"
        assert headers["cache-control"] == "no-store"


def test_browsers_look_for_a_newer_page_after_an_update(make, tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("page")
    (tmp_path / "assets" / "index-1a2b.js").write_text("code")
    client = make(web_dir=tmp_path)
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert "immutable" in client.get("/assets/index-1a2b.js").headers["cache-control"]
    missing = client.get("/assets/index-3c4d.js")
    assert missing.status_code == 404 and missing.headers["cache-control"] == "no-cache"


def test_saving_a_drive(client):
    drive = client.get("/api/drives").json()[0]
    assert drive["needs_setup"] and not drive["saved"]
    changes = {"name": " Top ", "location": "Rack 2", "read_offset": -102}
    saved = client.put(f"/api/drives/{drive['id']}", json=changes).json()
    assert (saved["name"], saved["read_offset"]) == ("Top", -102)
    assert saved["saved"] and not saved["needs_setup"]
    assert client.delete(f"/api/drives/{drive['id']}").status_code == 204
    assert not client.get("/api/drives").json()[-1]["saved"]


@pytest.mark.parametrize(
    "changes",
    [
        {"read_offset": 99999},
        {"read_offset": 6.5},
        {"read_offset": "6"},
        {"name": "x" * 61},
        {"type": "toaster"},
        {"surprise": 1},
    ],
)
def test_bad_drive_settings_are_refused(client, changes):
    drive = client.get("/api/drives").json()[0]
    assert client.put(f"/api/drives/{drive['id']}", json=changes).status_code == 422
    assert not client.get("/api/drives").json()[0]["saved"]


def test_unknown_drive(client):
    assert client.put("/api/drives/nope", json={}).status_code == 404
    assert client.delete("/api/drives/nope").status_code == 404


def test_appearance_is_saved_for_every_browser(client):
    def shown():
        return client.get("/api/status").json()["appearance"]

    assert shown() == {"theme": "dark", "highlight": "lime"}
    choice = {"theme": "device", "highlight": "mint"}
    assert client.put("/api/appearance", json=choice).status_code == 204
    assert shown() == choice
    client.cookies.clear()  # The sign-in page uses it too.
    assert shown() == choice


@pytest.mark.parametrize(
    "choice",
    [
        {"theme": "dark"},
        {"theme": "dark", "highlight": "#ff0000"},
        {"theme": "sepia", "highlight": "yellow"},
    ],
)
def test_unknown_appearance_is_refused(client, choice):
    assert client.put("/api/appearance", json=choice).status_code == 422


def test_an_unreadable_appearance_falls_back_to_the_default(make):
    client = make()
    with client.app.state.database.change() as db:
        db.execute("INSERT INTO settings VALUES ('appearance', '{\"theme\": 1}')")
    shown = client.get("/api/status").json()["appearance"]
    assert shown == {"theme": "dark", "highlight": "lime"}


def test_oversized_requests_are_refused(client):
    assert client.post("/api/sign-in", content=b"x" * 70_000).status_code == 413


def test_simulation_is_missing_with_real_drives(tmp_path):
    database = Database(":memory:")
    config = Config(sys_dir=tmp_path, disable_login=True)
    with TestClient(create_app(config, database), base_url="http://localhost") as c:
        assert c.post("/api/simulation/SIM0000/open").status_code in (404, 405)
        assert c.get("/api/status").json()["simulated"] is False
    database.close()


# --- Sign-in turned off


def test_sign_in_turned_off(make):
    client = make(disable_login=True)
    status = client.get("/api/status").json()
    assert status["login_disabled"] and status["signed_in"]
    assert not status["setup_needed"]
    assert client.get("/api/drives").status_code == 200
    reply = client.post("/api/setup", json={"code": "x", "password": GOOD})
    assert reply.status_code == 409


@pytest.mark.parametrize("disable_login", [True, False])
def test_only_local_names_work(make, disable_login):
    hosts = frozenset({"cds.example.com"})
    client = make(disable_login=disable_login, allowed_hosts=hosts)
    for host, expected in {
        "evil.example": 421,
        "cds.example.com": 200,
        "192.168.1.5:8080": 200,
        "[::1]:8080": 200,
        "server": 200,
    }.items():
        reply = client.get("/api/status", headers={"host": host})
        assert reply.status_code == expected, host


def test_an_unknown_name_is_explained(make):
    reply = make().get("/", headers={"host": "cds.example.com"})
    assert reply.status_code == 421 and "GWHIPPER_ALLOWED_HOSTS" in reply.text
    assert reply.headers["content-type"].startswith("text/plain")


def test_other_sites_cant_load_anything(client):
    for site, expected in {"cross-site": 403, "same-site": 403, "none": 200}.items():
        reply = client.get("/api/drives", headers={"sec-fetch-site": site})
        assert reply.status_code == expected, site
    # A link on another site can still open gwhipper.
    reply = client.get("/", headers={"sec-fetch-site": "cross-site"})
    assert reply.status_code != 403


def test_a_neighbor_cant_lock_out_a_browser_that_signed_in_before(client):
    """Behind a reverse proxy, everyone can seem to have the same address."""
    assert client.post("/api/sign-out").status_code == 204
    neighbor = {"cookie": "x=y"}
    for _ in range(6):
        reply = client.post("/api/sign-in", json={"password": "x"}, headers=neighbor)
    assert reply.status_code == 429
    assert client.post("/api/sign-in", json={"password": GOOD}).status_code == 204


def test_who_is_asking():
    assert who("192.168.1.5") == who("::ffff:192.168.1.5") == "192.168.1.5"
    # One device can use every address that starts the same way.
    assert who("2001:db8:1:2::5") == who("2001:db8:1:2:9::1") == "2001:db8:1:2::/64"
    assert who("2001:db8:1:3::5") != who("2001:db8:1:2::5")
    assert who("testclient") == "testclient"


def test_trusted_proxies():
    env = {"GWHIPPER_TRUSTED_PROXIES": "172.18.0.2, 10.0.0.0/8"}
    config = Config.from_environment(env)
    assert config.trusted_proxies == ("172.18.0.2", "10.0.0.0/8")
    assert Config.from_environment({}).trusted_proxies == ()
    for wrong in ("*", "proxy", "0.0.0.0/0", "::/0"):
        with pytest.raises(BadSetting):
            Config.from_environment({"GWHIPPER_TRUSTED_PROXIES": wrong})


def test_local_names():
    for name in ("localhost", "nas.local", "nas.lan:80", "10.0.0.1"):
        assert is_local_name(name, frozenset())
    for name in ("", "evil.com", "192.168.1.5.evil.com", "local.evil.com", "[bad"):
        assert not is_local_name(name, frozenset())


# --- Live updates. These call the server directly, because the test client waits
# --- for a reply to finish, and live updates never do.


async def live(app, cookie: str):
    """Yields each live event as (name, data)."""
    queue: asyncio.Queue = asyncio.Queue()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/events",
        "raw_path": b"/api/events",
        "query_string": b"",
        "headers": [(b"host", b"localhost"), (b"cookie", cookie.encode())],
        "client": ("127.0.0.1", 1),
        "server": ("127.0.0.1", 8080),
    }
    first = True

    async def receive():
        nonlocal first
        if first:
            first = False
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.Event().wait()

    task = asyncio.create_task(app(scope, receive, queue.put))
    text = ""
    try:
        while True:
            message = await asyncio.wait_for(queue.get(), 5)
            text += message.get("body", b"").decode()
            while "\n\n" in text:
                block, text = text.split("\n\n", 1)
                fields = dict(
                    line.split(": ", 1) for line in block.splitlines() if ": " in line
                )
                if "event" in fields:
                    yield fields["event"], json.loads(fields.get("data", "null"))
            if message["type"] == "http.response.body" and not message.get("more_body"):
                return
    finally:
        task.cancel()


def test_live_updates_arrive_and_stop_after_signing_out(monkeypatch):
    monkeypatch.setattr(app_module, "_SESSION_CHECK_SECONDS", 0.05)

    async def scenario():
        database = Database(":memory:")
        app = create_app(Config(simulated_drives=2), database)
        auth, monitor = app.state.auth, app.state.monitor
        token = auth.set_up(auth.setup_code, GOOD, "a")
        await monitor.refresh()
        events = live(app, f"{app_module.COOKIE}={token}")
        name, update = await anext(events)
        assert name == "update" and len(update["drives"]) == 2
        monitor._detector.unplug("SIM0001")
        await monitor.refresh()
        name, update = await anext(events)
        assert name == "update" and len(update["drives"]) == 1
        auth.sign_out(token)
        assert (await anext(events))[0] == "signed-out"
        assert [e async for e in events] == []
        database.close()

    asyncio.run(scenario())


# --- Settings from the Docker configuration


def test_settings_from_the_environment():
    config = Config.from_environment(
        {"GWHIPPER_DISABLE_LOGIN": "True", "GWHIPPER_ALLOWED_HOSTS": "A.example, b"}
    )
    assert config.disable_login and config.allowed_hosts == {"a.example", "b"}
    assert not Config.from_environment({}).disable_login


@pytest.mark.parametrize(
    "env",
    [
        {"GWHIPPER_DISABLE_LOGIN": "ture"},
        {"GWHIPPER_PORT": "http"},
        {"GWHIPPER_SIMULATED_DRIVES": "-1"},
    ],
)
def test_a_mistyped_setting_stops_the_start(env):
    with pytest.raises(BadSetting):
        Config.from_environment(env)


def test_gwhipper_says_who_it_is(capsys, monkeypatch):
    # MusicBrainz blocks programs that don't say how to reach their makers.
    assert re.fullmatch(r"gwhipper/[\d.]+\S* \(https://\S+/gwhipper\)", USER_AGENT)
    monkeypatch.setattr("sys.argv", ["gwhipper", "--version"])
    with pytest.raises(SystemExit) as ended:
        main()
    assert ended.value.code == 0
    assert capsys.readouterr().out.startswith("gwhipper ")
