"""Runs whipper for one rip, and makes sure that it stops when asked to."""

import asyncio
import codecs
import os
import signal
import sys
from collections.abc import Callable, Mapping
from contextlib import suppress

from gwhipper.rips.folders import Workplace
from gwhipper.whipper.output import Progress

# Passed on to whipper. It has no use for anything else, such as gwhipper's settings.
_PASSED_ON = (
    "PATH",
    "LANG",
    "SYSTEMROOT",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "SSL_CERT_FILE",
)
_SECONDS_TO_STOP = 5.0


def _environment(place: Workplace, extra: Mapping[str, str]) -> dict[str, str]:
    """Every rip has settings of its own.

    whipper remembers drives by make, model and firmware, so identical drives would
    otherwise share an entry.
    """
    passed = {name: os.environ[name] for name in _PASSED_ON if name in os.environ}
    return {
        **passed,
        "HOME": str(place.settings),
        "XDG_CONFIG_HOME": str(place.settings),
        "XDG_DATA_HOME": str(place.settings),
        "TMPDIR": str(place.temporary),
        "PYTHONUNBUFFERED": "1",
        "PYTHONIOENCODING": "utf-8",
        **extra,
    }


async def run_whipper(
    command: list[str],
    place: Workplace,
    progress: Progress,
    on_change: Callable[[], None],
    extra: Mapping[str, str] | None = None,
) -> int:
    """Returns whipper's exit code. Cancel the task to stop whipper."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=place.files,
        env=_environment(place, extra or {}),
        start_new_session=sys.platform != "win32",
    )

    async def follow(name: str, stream: asyncio.StreamReader | None) -> None:
        assert stream  # noqa: S101 - both were asked for above
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while data := await stream.read(4096):
            progress.feed(name, decoder.decode(data))
            on_change()
        progress.feed(name, "\n")

    try:
        async with asyncio.TaskGroup() as following:
            following.create_task(follow("out", process.stdout))
            following.create_task(follow("log", process.stderr))
        return await process.wait()
    finally:
        await _stop(process)


async def _stop(process: asyncio.subprocess.Process) -> None:
    """Stop whipper and the programs it started, such as cd-paranoia."""
    for force in (False, True):
        if process.returncode is not None:
            return
        _signal(process, force)
        with suppress(TimeoutError):
            await asyncio.wait_for(process.wait(), _SECONDS_TO_STOP)
        if process.returncode is not None:
            break
    if sys.platform != "win32":
        # A program that whipper started could outlive it, and keep the drive busy.
        _signal(process, force=True)


def _signal(process: asyncio.subprocess.Process, force: bool) -> None:
    with suppress(ProcessLookupError):
        if sys.platform == "win32":
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)
