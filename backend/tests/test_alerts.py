import asyncio
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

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
     "file:///etc/passwd", "blink1://"],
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
