"""Finding rips that have ended."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from gwhipper.rips.model import RipState


@dataclass(frozen=True)
class Entry:
    """Just enough of a rip to find it."""

    id: int
    state: RipState
    title: str
    artist: str


def _plain(text: str) -> str:
    """Without accents, capitals and punctuation, so that "rem" finds "R.E.M."."""
    letters = unicodedata.normalize("NFKD", text).casefold()
    letters = "".join(c for c in letters if not unicodedata.combining(c))
    joined = re.sub(r"['`.\u2018\u2019]", "", letters)  # as in "R.E.M." and "don't"
    return re.sub(r"[\W_]+", " ", joined).strip()


def find(entries: Iterable[Entry], words: str, result: RipState | None) -> list[Entry]:
    """Every word has to be in the album's name or its artist."""
    wanted = _plain(words).split()
    exact = words.strip().casefold() if not wanted else ""  # such as "!!!"
    found = []
    for entry in entries:
        text = f"{entry.title} {entry.artist}"
        if result and entry.state is not result:
            continue
        if exact in text.casefold() and all(w in _plain(text) for w in wanted):
            found.append(entry)
    return found
