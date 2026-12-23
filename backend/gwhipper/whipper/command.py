"""The options that a rip gives to whipper."""

import configparser
from dataclasses import dataclass
from pathlib import Path

from gwhipper.rips.folders import ALBUM
from gwhipper.settings import CoverArt, RipOptions

# whipper picks a matching release by itself unless it's told which one. This
# matches none of them, which leaves the disc unknown.
_NO_RELEASE = "none"


@dataclass(frozen=True)
class Analyzed:
    """A drive as whipper recognizes it, and what its analysis found."""

    vendor: str
    model: str
    release: str  # whipper's word for the firmware's revision
    defeats_cache: bool


@dataclass(frozen=True)
class Order:
    """Everything whipper needs to know for one rip."""

    device: str
    read_offset: int
    release_id: str | None
    options: RipOptions
    allow_cdr: bool
    files: str = "%t. %n"  # the pattern for the names of the music files
    windows_names: bool = True
    drive: Analyzed | None = None  # None if it was never analyzed


def arguments(order: Order) -> list[str]:
    # gwhipper ejects the disc itself, and never closes a tray: most slim drives
    # can only be closed by hand.
    words = ["--eject=never", "--drive-auto-close=no"]
    words += ["cd", f"--device={order.device}", "rip"]
    words.append(f"--offset={order.read_offset}")
    words.append(f"--max-retries={order.options.max_retries}")
    words.append(f"--release-id={order.release_id or _NO_RELEASE}")
    words.append(f"--track-template={ALBUM}/{order.files}")
    words.append(f"--disc-template={ALBUM}/%A - %d")
    if order.release_id is None:
        words.append("--unknown")
    elif order.options.cover_art is not CoverArt.OFF:
        words.append(f"--cover-art={order.options.cover_art}")
    if order.options.keep_going:
        words.append("--keep-going")
    if order.allow_cdr:
        words.append("--cdr")
    return words


def write_settings(folder: Path, order: Order) -> None:
    """whipper has no option for this, only its settings file."""
    place = folder / "whipper"
    place.mkdir(parents=True, exist_ok=True)
    settings = configparser.ConfigParser()
    settings["main"] = {"path_filter_vfat": str(order.windows_names)}
    if order.drive:
        # whipper only writes this in its log. It doesn't rip any differently.
        found = {
            "vendor": order.drive.vendor.strip(),
            "model": order.drive.model.strip(),
            "release": order.drive.release.strip(),
            "defeats_cache": str(order.drive.defeats_cache),
        }
        settings["drive:gwhipper"] = {k: v.replace("%", "%%") for k, v in found.items()}
    with (place / "whipper.conf").open("w", encoding="utf-8") as file:
        settings.write(file)
