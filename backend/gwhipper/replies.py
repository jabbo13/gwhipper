"""Limits the replies that Apprise reads.

Apprise uses the "requests" library, which unpacks a whole reply into memory. A small
compressed reply could then become big enough to stop gwhipper and every rip. Nothing
else in gwhipper uses that library: its own requests have limits where they are made.
"""

import time
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import HTTPError

_MOST_BYTES = 1024 * 1024  # A usual reply has a few hundred.
_MOST_SECONDS = 30.0
_PART = 16 * 1024

_usual_response = HTTPAdapter.build_response


def _limited_response(
    self: HTTPAdapter, req: requests.PreparedRequest, resp: Any
) -> requests.Response:
    response = _usual_response(self, req, resp)
    content = bytearray()
    until = time.monotonic() + _MOST_SECONDS
    try:
        for part in resp.stream(_PART, decode_content=True):
            content += part
            if len(content) > _MOST_BYTES:
                raise requests.exceptions.ContentDecodingError("The reply is too big")
            if time.monotonic() > until:
                raise requests.exceptions.ReadTimeout("The reply takes too long")
    except (HTTPError, OSError) as error:
        resp.close()
        if isinstance(error, requests.RequestException):
            raise
        raise requests.exceptions.ConnectionError("The reply can't be read") from None
    resp.release_conn()
    # This is how "requests" itself remembers a reply that was read.
    response._content = bytes(content)
    response._content_consumed = True
    return response


def limit_replies() -> None:
    HTTPAdapter.build_response = _limited_response  # type: ignore[method-assign]
