"""What the tests of whole rips share."""

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gwhipper.api.app import create_app
from gwhipper.config import Config
from gwhipper.database import Database
from gwhipper.notify import Alerts
from gwhipper.rips import folders as folders_module


class Box:
    """A running gwhipper with simulated drives."""

    def __init__(self, folder: Path, seconds: float) -> None:
        self.folder = folder
        self.database = Database(folder / "gwhipper.db")
        config = Config(
            simulated_drives=3,
            simulated_track_seconds=seconds,
            data_dir=folder,
            output_dir=folder / "output",
            disable_login=True,
            check_interval=0.05,
        )
        self.app = create_app(config, self.database)
        self.client = TestClient(self.app, base_url="http://localhost")
        self.client.__enter__()
        # The first look at the drives may take a moment.
        self.until(lambda: self.get("drives"))

    def close(self) -> None:
        self.client.__exit__(None, None, None)
        self.database.close()

    def drive(self, n: int = 0) -> dict:
        serial = f"SIM{n:04d}"
        return next(d for d in self.get("drives") if d["serial"] == serial)

    def get(self, path: str):
        return self.client.get(f"/api/{path}").json()

    def post(self, path: str, body=None) -> int:
        reply = self.client.post(f"/api/{path}", json=body or {})
        self.reason = reply.json()["detail"] if reply.status_code >= 400 else None
        return reply.status_code

    def until(self, check, seconds: float = 15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if found := check():
                return found
            time.sleep(0.02)
        raise AssertionError(f"Waited in vain. {self.get('drives')}")

    def insert(self, kind: str, n: int = 0) -> dict:
        assert self.post(f"simulation/SIM{n:04d}/{kind}") == 204

        def identified():
            disc = self.drive(n)["disc"]
            return disc and disc["lookup"] != "looking" and disc

        return self.until(identified)

    def set_up(self, n: int = 0) -> None:
        changes = {"name": f"Drive {n}", "read_offset": 6}
        path = f"/api/drives/{self.drive(n)['id']}"
        assert self.client.put(path, json=changes).status_code == 200

    def rip(self, n: int = 0, **body) -> int:
        return self.post(f"drives/{self.drive(n)['id']}/rip", body)

    def state(self, state: str, n: int = 0) -> dict:
        def reached():
            rip = self.drive(n)["rip"]
            return rip and rip["state"] == state and rip

        return self.until(reached)

    @property
    def failed(self) -> list:
        return self.app.state.manager.undecided

    def files(self, name: str) -> list[str]:
        folder = self.folder / "output" / name
        return sorted(p.relative_to(folder).as_posix() for p in folder.glob("*/*"))


@pytest.fixture
def told(monkeypatch):
    """The titles of every alert."""
    titles: list[str] = []

    def tell(self, kind, title, body):
        titles.append(title)

    monkeypatch.setattr(Alerts, "tell", tell)
    return titles


@pytest.fixture
def make(tmp_path, monkeypatch, told):
    monkeypatch.setattr(folders_module, "SPACE_NEEDED", 0)
    boxes = []

    def build(seconds: float = 0.02) -> Box:
        boxes.append(Box(tmp_path, seconds))
        return boxes[-1]

    yield build
    for box in boxes:
        box.close()


@pytest.fixture
def box(make):
    box = make()
    box.set_up()
    return box
