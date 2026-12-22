"""What MusicBrainz says about a disc."""

from pydantic import BaseModel, ConfigDict


class ReleaseTrack(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    artist: str


class Release(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    artist: str
    sort_artist: str = ""
    various: bool = False  # a compilation of several artists
    kind: str = ""  # such as "Album" or "Compilation"
    date: str = ""
    countries: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    catalog_numbers: tuple[str, ...] = ()
    barcode: str = ""
    packaging: str = ""
    comment: str = ""  # MusicBrainz calls this the disambiguation
    disc_number: int = 1
    disc_total: int = 1
    disc_title: str = ""  # MusicBrainz calls this the title of the medium
    tracks: tuple[ReleaseTrack, ...] = ()
