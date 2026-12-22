import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from gwhipper.api import app as app_module
from gwhipper.api.app import create_app
from gwhipper.api.protection import is_local_name
from gwhipper.config import BadSetting, Config
from gwhipper.database import Database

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

    assert shown() == {"theme": "dark", "highlight": "yellow"}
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
    assert shown == {"theme": "dark", "highlight": "yellow"}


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


def test_without_sign_in_only_local_names_work(make):
    client = make(disable_login=True, allowed_hosts=frozenset({"cds.example.com"}))
    for host, expected in {
        "evil.example": 421,
        "cds.example.com": 200,
        "192.168.1.5:8080": 200,
        "[::1]:8080": 200,
        "server": 200,
    }.items():
        reply = client.get("/api/drives", headers={"host": host})
        assert reply.status_code == expected, host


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
