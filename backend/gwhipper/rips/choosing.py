"""Which release a disc is, if that is clear or gwhipper may pick one."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from gwhipper.discs.barcode import plain
from gwhipper.metadata.model import Release


class ChosenBy(StrEnum):
    BARCODE = "barcode"
    COUNTRY = "country"
    ONLY_MATCH = "only_match"


class Doubt(StrEnum):
    """Why someone should check the only release that matches."""

    BARCODE = "barcode"  # it isn't the one on the disc
    COUNTRY = "country"  # it isn't the preferred one
    OTHERS = "others"  # the album has others that fit, or that can't be ruled out


@dataclass(frozen=True)
class Preference:
    """What decides for automatic rips when the barcode can't."""

    country: str = ""
    other_country: bool = False  # the only match may be from elsewhere


@dataclass(frozen=True)
class Choice:
    """Without a release, someone has to choose."""

    release: Release | None = None
    by: ChosenBy | None = None
    doubt: Doubt | None = None


def same_barcode(releases: Sequence[Release], barcode: str) -> list[Release]:
    wanted = plain(barcode)
    return [r for r in releases if wanted and plain(r.barcode) == wanted]


def choose(
    releases: Sequence[Release],
    barcode: str,
    preference: Preference | None = None,
    *,
    pick: bool,
) -> Choice:
    """Without permission to pick, someone chooses if several match."""
    if not pick and len(releases) > 1:
        return Choice()
    same = same_barcode(releases, barcode)
    if len(same) == 1:
        return Choice(same[0], ChosenBy.BARCODE)
    single = len(releases) == 1
    if plain(barcode) and not same and any(plain(r.barcode) for r in releases):
        return Choice(doubt=Doubt.BARCODE if single else None)

    left = same or releases
    if preference and preference.country:
        local = [r for r in left if preference.country in r.country_codes]
        if single and not local and not preference.other_country:
            return Choice(doubt=Doubt.COUNTRY)
        if len(local) == 1 and not single:
            return Choice(local[0], ChosenBy.COUNTRY)
    return Choice(releases[0], ChosenBy.ONLY_MATCH) if single else Choice()
