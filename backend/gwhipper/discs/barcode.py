"""The barcode that many CDs have stored on the disc.

The CD standard calls it the Media Catalog Number. whipper writes it to the cue sheet
as "CATALOG", but only during a rip. gwhipper needs it before that.
"""

import os
import re

# From the kernel's include/uapi/linux/cdrom.h
_GET_MCN = 0x5311
_SIZE = 14  # 13 digits and an empty byte
_FULL = re.compile(r"\d{13}", re.ASCII)


def plain(barcode: str) -> str:
    """Comparable: the same barcode may be written with zeros at its start."""
    return re.sub(r"\D", "", barcode, flags=re.ASCII).lstrip("0")


def checked(text: str) -> str:
    """What a drive read, or nothing if it can't be a barcode.

    Some discs and drives give zeros or noise. The last digit of a real barcode
    follows from the others.
    """
    if not _FULL.fullmatch(text):
        return ""
    total = sum(int(d) * (3 if n % 2 else 1) for n, d in enumerate(text))
    return text if total % 10 == 0 and plain(text) else ""


def read_barcode(device: str) -> str:
    """Ask a drive for the barcode of its disc. Empty if there is none."""
    import fcntl

    fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        answer = fcntl.ioctl(fd, _GET_MCN, bytes(_SIZE))
    finally:
        os.close(fd)
    return checked(answer.split(b"\0")[0].decode("ascii", "replace"))
