"""Protects every request, whichever part of the app it is for."""

import ipaddress
import json
from collections.abc import Mapping
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_LOCAL_ENDINGS = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localhost")
_MAX_BODY = 64 * 1024
_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'; object-src 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def is_local_name(host_header: str, allowed: frozenset[str]) -> bool:
    """Is this an address that only makes sense on a home or office network?"""
    try:
        name = (urlsplit(f"//{host_header}").hostname or "").rstrip(".")
    except ValueError:
        return False
    if name in allowed:
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return bool(name) and ("." not in name or name.endswith(_LOCAL_ENDINGS))


def from_another_site(headers: Mapping[str, str]) -> bool:
    """Did another website cause this request?"""
    site = headers.get("sec-fetch-site")
    if site is not None:
        return site != "same-origin"
    origin = headers.get("origin")
    if origin is None:
        return False  # Browsers always send it with requests that change things.
    return urlsplit(origin).netloc.lower() != headers.get("host", "").lower()


class Protection:
    """Refuses requests from other sites and adds security headers.

    Without a password, a hostile website could point its own name at this
    machine and act as if it were gwhipper's page. So, when sign-in is turned
    off, only local names and addresses are accepted.
    """

    def __init__(
        self, app: ASGIApp, login_disabled: bool, allowed_hosts: frozenset[str]
    ) -> None:
        self._app = app
        self._local_only = login_disabled
        self._allowed = allowed_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        headers = Headers(scope=scope)

        async def send_protected(message: Message) -> None:
            if message["type"] == "http.response.start":
                added = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    added[name] = value
                if scope["path"].startswith("/api/"):
                    added.setdefault("Cache-Control", "no-store")
            await send(message)

        if self._local_only and not is_local_name(
            headers.get("host", ""), self._allowed
        ):
            await _refuse(send_protected, 421, "unknown_host")
        elif scope["method"] not in _SAFE_METHODS and from_another_site(headers):
            await _refuse(send_protected, 403, "other_site")
        elif not _small(headers):
            await _refuse(send_protected, 413, "too_large")
        else:
            await self._app(scope, receive, send_protected)


def _small(headers: Headers) -> bool:
    if "transfer-encoding" in headers:
        return False
    length = headers.get("content-length", "0")
    return length.isdecimal() and int(length) <= _MAX_BODY


async def _refuse(send: Send, status: int, reason: str) -> None:
    body = json.dumps({"detail": reason}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
