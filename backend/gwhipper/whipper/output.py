"""Turns what whipper prints during a rip into progress.

whipper also prints names from MusicBrainz, which anyone can edit. So a message only
counts where whipper writes it: from the start of a line, and in the right stream.
"""

import re
from collections import deque

from gwhipper.rips.model import TrackState

_OF = r"track (\d{1,3}) of \d{1,3}(?: \(try (\d{1,6})\))?"
# These are in whipper's output...
_READING = re.compile(rf"(Reading|Verifying) {_OF}[^%]{{0,60}}?(\d{{1,3}}) %")
_ONLY_PROGRESS = re.compile(r"\d %$")
_MATCHING = "Matching releases:"
_DIFFERED = re.compile(r"CRCs did not match for track (\d{1,3})")
# ...and these in its log, after the level and the part of whipper.
_FROM = re.compile(r"[A-Z]{1,10}:[\w.]{1,100}:")
_STARTED = re.compile(rf"ripping {_OF}:(?: (.+\.flac)$)?")
_RIPPED = re.compile(r"CRCs match for track (\d{1,3})")
_GAVE_UP = re.compile(r"giving up on track (\d{1,3}) after")
_CDR = "inserted disc seems to be a CD-R"
_NO_METADATA = "continuing without metadata"
_NO_DETAILS = "unable to retrieve disc metadata"
_LONGEST_LINE = 1000  # The rest of a longer line can only be part of a name.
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
        self.messages: deque[str] = deque(maxlen=500)
        self.now = (
            ""  # the line that whipper keeps rewriting, such as "Reading ... 40 %"
        )
        self._rest = {"out": "", "log": ""}

    def feed(self, stream: str, text: str) -> None:
        """Take in text from whipper's output ("out") or its log ("log")."""
        parts = re.split(r"[\r\n]", self._rest[stream] + text)
        self._rest[stream] = parts.pop()[:_LONGEST_LINE]
        for part in parts:
            if line := part[:_LONGEST_LINE].strip():
                self._line(stream, line)

    def _line(self, stream: str, line: str) -> None:
        is_progress = _ONLY_PROGRESS.search(line)
        self.now = line[:500] if is_progress else ""
        if stream == "out" and (found := _READING.match(line)):
            action, number, attempt, percent = found.groups()
            if int(number) == self.current:
                self.attempt = int(attempt or 1)
                done = _ONE_READ * int(percent) / 100
                self.fraction = done + (_ONE_READ if action == "Verifying" else 0)
            return
        if is_progress:
            return
        self.messages.append(line[:500])
        if stream == "out":
            self._output(line)
        elif found := _FROM.match(line):
            self._log(line[found.end() :])

    def _output(self, line: str) -> None:
        if line == _MATCHING:
            self.looked_up = True
        elif found := _DIFFERED.fullmatch(line):
            self._end(int(found[1]), TrackState.FAILED)
            self.reads_differ = True

    def _log(self, message: str) -> None:
        if found := _STARTED.match(message):
            self.current = int(found[1])
            self.attempt = int(found[2] or 1)
            self.fraction = 0.0
            self.tracks[self.current] = TrackState.RIPPING
            self.looked_up = True
            if found[3]:
                self.files[self.current] = found[3]
        elif found := _RIPPED.match(message):
            self._end(int(found[1]), TrackState.RIPPED)
        elif found := _GAVE_UP.match(message):
            self._end(int(found[1]), TrackState.FAILED)
        elif message.startswith(_NO_METADATA):
            self.looked_up = True
        elif message.startswith(_CDR):
            self.is_cdr = True
        elif message.startswith(_NO_DETAILS):
            self.no_details = True

    def _end(self, number: int, state: TrackState) -> None:
        self.tracks[number] = state
        self.current = None
        self.fraction = 0.0
        self.attempt = 1
