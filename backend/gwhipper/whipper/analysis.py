"""Asks whipper whether a drive's audio cache can be defeated."""

import configparser
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from gwhipper.rips.folders import Workplace
from gwhipper.whipper.output import Progress
from gwhipper.whipper.process import run_whipper


def read_result(settings: Path) -> bool | None:
    """What whipper saved in its settings file. None if it couldn't tell.

    That file is made for reading, unlike the wording of whipper's messages.
    """
    parser = configparser.ConfigParser(inline_comment_prefixes=";", interpolation=None)
    try:
        parser.read(settings / "whipper" / "whipper.conf", encoding="utf-8")
        for name in parser.sections():
            if name.startswith("drive:") and "defeats_cache" in parser[name]:
                return parser.getboolean(name, "defeats_cache")
    except (configparser.Error, ValueError):
        return None
    return None


async def analyze(
    command: Sequence[str], device: str, extra: Mapping[str, str]
) -> bool | None:
    """Needs an audio CD in the drive. Cancel the task to stop whipper."""
    with tempfile.TemporaryDirectory(
        prefix="gwhipper-", ignore_cleanup_errors=True
    ) as folder:
        place = Workplace(*(Path(folder) / n for n in ("files", "tmp", "settings")))
        for part in (place.files, place.temporary, place.settings):
            part.mkdir()
        words = [*command, "drive", "analyze", f"--device={device}"]
        await run_whipper(words, place, Progress(), lambda: None, extra)
        return read_result(place.settings)
