"""Turns what whipper prints during a rip into progress."""

import re
from collections import deque

from gwhipper.rips.model import TrackState

_READING = re.compile(
    r"(Reading|Verifying) track (\d+) of \d+(?: \(try (\d+)\))?.*?(\d+) %"
)
_STARTED = re.compile(
    r"ripping track (\d+) of \d+(?: \(try (\d+)\))?:(?: (.+\.flac)$)?"
)
_RIPPED = re.compile(r"CRCs match for track (\d+)")
_GAVE_UP = re.compile(r"giving up on track (\d+) after")
_DIFFERED = re.compile(r"CRCs did not match for track (\d+)")
_ONLY_PROGRESS = re.compile(r"\d+ %\s*$")
# whipper reads each track twice. Encoding it takes very little of the time.
_ONE_READ = 0.48


class Progress:
    """What has happened so far. Feed it everything whipper prints."""

    def __init__(self) -> None:
        self.tracks: dict[int, TrackState] = {}
        self.files: dict[int, str] = {}
        self.current: int | None = None
        self.attempt = 1
        self.fraction = 0.0  # of the current track
        self.looked_up = False  # whipper is done with MusicBrainz
        self.is_cdr = False
        self.no_details = False
        self.reads_differ = False
        self.messages: deque[str] = deque(maxlen=60)
        self._rest = {"out": "", "log": ""}

    def feed(self, stream: str, text: str) -> None:
        """Take in text from whipper's output ("out") or its log ("log")."""
        parts = re.split(r"[\r\n]", self._rest[stream] + text)
        self._rest[stream] = parts.pop()[-10_000:]
        for part in parts:
            if part.strip():
                self._line(part.strip())

    def _line(self, line: str) -> None:
        if found := _READING.search(line):
            action, number, attempt, percent = found.groups()
            if int(number) == self.current:
                self.attempt = int(attempt or 1)
                done = _ONE_READ * int(percent) / 100
                self.fraction = done + (_ONE_READ if action == "Verifying" else 0)
            return
        if _ONLY_PROGRESS.search(line):
            return
        self.messages.append(line[:500])
        if found := _STARTED.search(line):
            self.current = int(found[1])
            self.attempt = int(found[2] or 1)
            self.fraction = 0.0
            self.tracks[self.current] = TrackState.RIPPING
            self.looked_up = True
            if found[3]:
                self.files[self.current] = found[3]
        elif found := _RIPPED.search(line):
            self._end(int(found[1]), TrackState.RIPPED)
        elif found := _GAVE_UP.search(line):
            self._end(int(found[1]), TrackState.FAILED)
        elif found := _DIFFERED.search(line):
            self._end(int(found[1]), TrackState.FAILED)
            self.reads_differ = True
        elif "Matching releases:" in line or "continuing without metadata" in line:
            self.looked_up = True
        elif "inserted disc seems to be a CD-R" in line:
            self.is_cdr = True
        elif "unable to retrieve disc metadata" in line:
            self.no_details = True

    def _end(self, number: int, state: TrackState) -> None:
        self.tracks[number] = state
        self.current = None
        self.fraction = 0.0
        self.attempt = 1
