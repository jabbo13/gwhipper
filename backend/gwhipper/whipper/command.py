"""The options that a rip gives to whipper."""

from dataclasses import dataclass

from gwhipper.settings import CoverArt, RipOptions

# whipper picks a matching release by itself unless it's told which one. This
# matches none of them, which leaves the disc unknown.
_NO_RELEASE = "none"


@dataclass(frozen=True)
class Order:
    """Everything whipper needs to know for one rip."""

    device: str
    read_offset: int
    release_id: str | None
    options: RipOptions
    allow_cdr: bool


def arguments(order: Order) -> list[str]:
    # gwhipper ejects the disc itself, and never closes a tray: most slim drives
    # can only be closed by hand.
    words = ["--eject=never", "--drive-auto-close=no"]
    words += ["cd", f"--device={order.device}", "rip"]
    words.append(f"--offset={order.read_offset}")
    words.append(f"--max-retries={order.options.max_retries}")
    words.append(f"--release-id={order.release_id or _NO_RELEASE}")
    if order.release_id is None:
        words.append("--unknown")
    elif order.options.cover_art is not CoverArt.OFF:
        words.append(f"--cover-art={order.options.cover_art}")
    if order.options.keep_going:
        words.append("--keep-going")
    if order.allow_cdr:
        words.append("--cdr")
    return words
