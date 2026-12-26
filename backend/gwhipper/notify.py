"""Sends alerts to a phone or chat service, through Apprise."""

import asyncio
import logging
from enum import StrEnum
from typing import Any

import apprise
from apprise.manager_attachment import AttachmentManager
from apprise.manager_plugins import NotificationManager

from gwhipper.database import Database
from gwhipper.replies import limit_replies
from gwhipper.settings import AlertSwitches, load

log = logging.getLogger(__name__)
# Their own messages could contain a secret address, or parts of it.
for _name in ("apprise", "urllib3"):
    logging.getLogger(_name).setLevel(logging.CRITICAL + 1)

# These act on the computer that gwhipper runs on, not on a network service.
_ON_THIS_COMPUTER = (
    "dbus", "kde", "qt", "glib", "gio", "gnome", "macosx", "windows", "blink1",
    "syslog",
)  # fmt: skip
_manager: Any = NotificationManager  # Apprise leaves its types out here
_manager().disable(*_ON_THIS_COMPUTER)

# Some services can take a key or a template from a file. gwhipper has no use for that,
# and it could send a file of this computer to someone else.
_attachments: Any = AttachmentManager
_attachments().remove("file")
limit_replies()

_KEY = "alert_service"
_SECONDS = 30.0
_LONGEST_TITLE, _LONGEST_BODY = 200, 1500


class AlertKind(StrEnum):
    """The names match the switches in AlertSwitches."""

    STARTED = "started"
    FINISHED = "finished"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    SEVERAL_MATCH = "several_match"
    NONE_MATCH = "none_match"
    CDR = "cdr"
    ALREADY_HAVE = "already_have"
    DISC_PROBLEM = "disc_problem"
    NOT_AUDIO = "not_audio"


class BadAddress(Exception):
    """Apprise doesn't recognize this, or gwhipper doesn't allow it."""


def _service(address: str) -> apprise.NotifyBase:
    asset = apprise.AppriseAsset(
        app_id="gwhipper", app_desc="gwhipper", app_url="", async_mode=False
    )
    # Not chained to Apprise's error, which could contain the address.
    try:
        service = apprise.Apprise.instantiate(address, asset=asset)
    except Exception:
        service = None
    if not isinstance(service, apprise.NotifyBase):
        raise BadAddress from None
    return service


class Alerts:
    def __init__(self, database: Database) -> None:
        self._database = database
        self._sending: set[asyncio.Task[bool]] = set()

    def _address(self) -> str | None:
        rows = self._database.rows("SELECT value FROM settings WHERE key = ?", _KEY)
        return rows[0]["value"] if rows else None

    @property
    def service_name(self) -> str | None:
        """All that the page may know about the saved service."""
        address = self._address()
        if address is None:
            return None
        try:
            return str(_service(address).service_name)
        except BadAddress:
            return "Unknown service"

    def connect(self, address: str) -> None:
        address = address.strip()
        _service(address)
        with self._database.change() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (_KEY, address))

    def disconnect(self) -> None:
        with self._database.change() as db:
            db.execute("DELETE FROM settings WHERE key = ?", (_KEY,))

    async def send(self, title: str, body: str) -> bool:
        """Did the service accept it?"""
        address = self._address()
        if address is None:
            return False
        try:
            service = _service(address)
            async with asyncio.timeout(_SECONDS):
                # Saying that it's text keeps a name from becoming part of a web page.
                sent = await asyncio.to_thread(
                    service.notify,
                    body=body[:_LONGEST_BODY],
                    title=title[:_LONGEST_TITLE],
                    body_format=apprise.NotifyFormat.TEXT,
                )
        except Exception as error:
            log.warning("An alert couldn't be sent (%s).", type(error).__name__)
            return False
        if not sent:
            log.warning("The alert service didn't accept an alert.")
        return bool(sent)

    def tell(self, kind: AlertKind, title: str, body: str) -> None:
        """Send an alert in the background, if this kind is switched on."""
        if not getattr(load(self._database, AlertSwitches), kind):
            return
        task = asyncio.create_task(self.send(title, body))
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)

    async def finish(self) -> None:
        """Give alerts that are on their way a moment before gwhipper stops."""
        if self._sending:
            await asyncio.wait(self._sending, timeout=2)
