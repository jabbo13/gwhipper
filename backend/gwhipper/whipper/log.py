"""Reads the log that whipper writes at the end of a rip."""

from pathlib import Path
from typing import Any

import yaml

from gwhipper.rips.model import TrackState


def _state(track: dict[str, Any]) -> TrackState:
    if "skipped" in str(track.get("Status")):
        return TrackState.FAILED
    results = [
        str((track.get(f"AccurateRip {version}") or {}).get("Result", ""))
        for version in ("v1", "v2")
    ]
    if any(result == "Found, exact match" for result in results):
        return TrackState.ACCURATE
    if any(result.startswith("Found") for result in results):
        return TrackState.NO_MATCH
    return TrackState.NOT_IN_DATABASE


_LONGEST = 1024 * 1024  # in bytes. A usual log has less than a hundredth of this


def log_text(files: Path) -> str | None:
    """The log as whipper wrote it, or None if there is none."""
    for path in files.glob("**/*.log"):
        try:
            with path.open("rb") as file:
                return file.read(_LONGEST).decode("utf-8", "replace")
        except OSError:
            return None
    return None


def read_log(files: Path) -> dict[int, TrackState] | None:
    """How each track turned out. None if there is no readable log."""
    for path in files.glob("**/*.log"):
        try:
            log = yaml.safe_load(path.read_text(encoding="utf-8"))
            return {int(n): _state(track) for n, track in log["Tracks"].items()}
        except (OSError, yaml.YAMLError, ValueError, LookupError, TypeError):
            return None
        except AttributeError:
            return None
    return None
