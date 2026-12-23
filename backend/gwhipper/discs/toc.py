"""A disc's table of contents, and the disc ID that MusicBrainz knows it by."""

import base64
import hashlib
import os
import struct
from dataclasses import dataclass
from urllib.parse import urlencode

SECTORS_PER_SECOND = 75
_LEAD_IN = 150
# The gap between the music and the data on a CD that has both.
_SESSION_GAP = 11400

# From the kernel's include/uapi/linux/cdrom.h
_READ_HEADER = 0x5305
_READ_ENTRY = 0x5306
_AS_SECTORS = 1
_LEAD_OUT = 0xAA
_DATA_FLAG = 4


@dataclass(frozen=True)
class TocTrack:
    start: int  # in sectors
    audio: bool = True


@dataclass(frozen=True)
class Toc:
    tracks: tuple[TocTrack, ...]
    end: int

    @property
    def _audio_end(self) -> int:
        if self.tracks and not self.tracks[-1].audio:
            return self.tracks[-1].start - _SESSION_GAP
        return self.end

    @property
    def track_seconds(self) -> tuple[int, ...]:
        """How long each audio track is."""
        ends = [track.start for track in self.tracks[1:]] + [self.end]
        last = self._audio_end
        return tuple(
            round((min(end, last) - track.start) / SECTORS_PER_SECOND)
            for track, end in zip(self.tracks, ends, strict=True)
            if track.audio
        )

    @property
    def _offsets(self) -> list[int]:
        """Where the music ends, then where each track starts."""
        starts = [t.start + _LEAD_IN for t in self.tracks if t.audio]
        return [self._audio_end + _LEAD_IN, *starts]

    @property
    def attach_address(self) -> str:
        """MusicBrainz's page for adding this disc ID. whipper shows the same one."""
        count = len(self._offsets) - 1
        toc = " ".join(map(str, (1, count, *self._offsets)))
        query = urlencode({"toc": toc, "tracks": count, "id": self.disc_id})
        return f"https://musicbrainz.org/cdtoc/attach?{query}"

    @property
    def disc_id(self) -> str:
        """https://musicbrainz.org/doc/Disc_ID_Calculation

        Data tracks are left out in the same way as in whipper, because whipper
        must recognize the same disc.
        """
        count = len(self._offsets) - 1
        offsets = self._offsets + [0] * (99 - count)
        text = f"{1:02X}{count:02X}" + "".join(f"{o:08X}" for o in offsets)
        digest = hashlib.sha1(text.encode(), usedforsecurity=False).digest()
        return base64.b64encode(digest, b"._").decode().replace("=", "-")


def read_toc(device: str) -> Toc:
    """Ask a drive for the table of contents of its disc."""
    import fcntl

    fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        first, last = fcntl.ioctl(fd, _READ_HEADER, bytes(2))

        def entry(number: int) -> TocTrack:
            asked = struct.pack("=BBBxiB3x", number, 0, _AS_SECTORS, 0, 0)
            answer = fcntl.ioctl(fd, _READ_ENTRY, asked)
            _, control, _, start, _ = struct.unpack("=BBBxiB3x", answer)
            return TocTrack(start, not (control >> 4) & _DATA_FLAG)

        tracks = tuple(entry(number) for number in range(first, last + 1))
        return Toc(tracks, entry(_LEAD_OUT).start)
    finally:
        os.close(fd)
