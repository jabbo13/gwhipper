import asyncio
import json
import logging
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from gwhipper import notify
from gwhipper.database import Database
from gwhipper.notify import AlertKind, Alerts, BadAddress
from gwhipper.settings import AlertSwitches, save

SECRET = "s3cret-token"


@pytest.fixture
def service():
    """A tiny web server that receives alerts."""
    received: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers["content-length"])
            received.append(json.loads(self.rfile.read(size)))
            self.send_response(500 if "refuse" in self.path else 200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.received = received
    server.address = f"json://127.0.0.1:{server.server_port}/{SECRET}"
    yield server
    server.shutdown()


@pytest.fixture
def database():
    database = Database(":memory:")
    yield database
    database.close()


def test_switched_on_alerts_arrive(database, service):
    save(database, AlertSwitches(started=False))

    async def scenario():
        alerts = Alerts(database)
        alerts.tell(AlertKind.FINISHED, "Before", "Nothing is connected yet")
        await asyncio.sleep(0.05)
        alerts.connect(service.address)
        alerts.tell(AlertKind.STARTED, "Off", "This kind is off")
        alerts.tell(AlertKind.FINISHED, "Rip finished", "Paper Moons")
        await asyncio.wait(alerts._sending)

    asyncio.run(scenario())
    assert [m["title"] for m in service.received] == ["Rip finished"]


def test_every_alert_has_a_switch():
    assert {kind.value for kind in AlertKind} == set(AlertSwitches.model_fields)


def test_a_refused_alert_is_reported_without_the_secret(database, service, caplog):
    caplog.set_level(logging.DEBUG)
    alerts = Alerts(database)
    alerts.connect(service.address + "/refuse")
    assert asyncio.run(alerts.send("a", "b")) is False
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("gwhipper")]
    assert ours and not any(SECRET in text for text in ours)
    assert not any(r.name.startswith("apprise") for r in caplog.records)


@pytest.mark.parametrize(
    "address",
    ["", "nonsense", "nosuch://x", "dbus://", "gnome://", "windows://", "macosx://",
     "file:///etc/passwd", "blink1://", "syslog://",
     # These would send a file of this computer to someone else.
     "fcm://project/device/?mode=oauth2&keyfile=/etc/passwd",
     "fcm://project/device/?mode=oauth2&keyfile=file:///etc/passwd",
     "discord://1234567890/abcdefghijklmnop?template=/etc/passwd"],
)  # fmt: skip
def test_only_network_services_are_accepted(database, address):
    alerts = Alerts(database)
    with pytest.raises(BadAddress) as caught:
        alerts.connect(address)
    assert address == "" or address not in str(caught.value)
    assert alerts.service_name is None


def test_only_the_name_of_the_service_is_shown(database, service):
    alerts = Alerts(database)
    alerts.connect(service.address)
    assert alerts.service_name == "JSON"
    alerts.disconnect()
    assert alerts.service_name is None


@pytest.mark.parametrize("html", [False, True])
def test_names_are_only_text_in_an_email(database, monkeypatch, html):
    """Anyone can edit the names on MusicBrainz."""
    address = "mailto://someone:secret@example.com" + "?format=html" * html
    sent = []

    def keep(self, body, title="", body_format=None, **_):
        sent.append((title, body, body_format))
        return True

    alerts = Alerts(database)
    alerts.connect(address)
    kind = type(notify._service(address))
    monkeypatch.setattr(kind, "send", keep)
    link = "<a href='http://evil.example'>Sign in</a>"
    assert asyncio.run(alerts.send("Rip finished", f"{link} & more"))
    [(title, body, form)] = sent
    assert title == "Rip finished" and form == ("html" if html else "text")
    assert ("<a" in body, "&lt;a" in body) == (not html, html)


def test_long_alerts_are_shortened(database, service):
    alerts = Alerts(database)
    alerts.connect(service.address)
    assert asyncio.run(alerts.send("t" * 5000, "b" * 50_000))
    [message] = service.received
    assert len(message["title"]) == 200 and len(message["message"]) == 1500


def test_the_network_library_cant_log_the_address(database, caplog):
    """It would mention the address if the reply has headers that make no sense."""

    def answer(server):
        connection, _ = server.accept()
        with connection:
            received = b""
            while b"message" not in received:
                received += connection.recv(65536)
            connection.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nnonsense\r\nA: b\r\n\r\n"
            )

    caplog.set_level(logging.DEBUG)
    with socket.create_server(("127.0.0.1", 0)) as server:
        threading.Thread(target=answer, args=(server,), daemon=True).start()
        alerts = Alerts(database)
        alerts.connect(f"json://127.0.0.1:{server.getsockname()[1]}/{SECRET}")
        assert asyncio.run(alerts.send("a", "b"))
    assert SECRET not in caplog.text
