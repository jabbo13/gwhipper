"""What MusicBrainz says about a disc, or what someone typed."""

from typing import Self

from pydantic import BaseModel, ConfigDict

VARIOUS_ARTISTS = "Various Artists"


class TrackNames(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    artist: str


class ReleaseTrack(TrackNames):
    # Only for releases that whipper can't match, so that gwhipper tags the files.
    tags: dict[str, tuple[str, ...]] = {}


class Release(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str  # empty if someone typed the details
    group: str = ""  # the ID of its release group: all releases of the album
    title: str
    artist: str
    sort_artist: str = ""
    various: bool = False  # a compilation of several artists
    kind: str = ""  # such as "Album" or "Compilation"
    date: str = ""
    countries: tuple[str, ...] = ()
    country_codes: tuple[str, ...] = ()  # such as "US", or "XE" for Europe
    labels: tuple[str, ...] = ()
    catalog_numbers: tuple[str, ...] = ()
    barcode: str = ""
    packaging: str = ""
    comment: str = ""  # MusicBrainz calls this the disambiguation
    disc_number: int = 1
    disc_total: int = 1
    disc_title: str = ""  # MusicBrainz calls this the title of the medium
    tracks: tuple[ReleaseTrack, ...] = ()
    tags: dict[str, tuple[str, ...]] = {}

    @property
    def has_every_name(self) -> bool:
        """Nothing is left to type. MusicBrainz's releases are used as they are."""
        return bool(self.id) or all(t.title and t.artist for t in self.tracks)


class Details(BaseModel):
    """What someone typed about a CD that MusicBrainz doesn't recognize."""

    model_config = ConfigDict(frozen=True)

    album: str
    artist: str = ""  # empty if each track has its own
    year: str = ""
    disc_number: int = 1
    disc_total: int = 1
    various: bool = False
    tracks: tuple[TrackNames, ...] = ()

    def as_release(self, track_count: int) -> Release:
        artist = VARIOUS_ARTISTS if self.various else self.artist
        nothing = TrackNames(title="", artist="")
        typed = (*self.tracks, *[nothing] * track_count)[:track_count]
        return Release(
            id="",
            title=self.album,
            artist=artist,
            various=self.various,
            date=self.year,
            disc_number=self.disc_number,
            disc_total=self.disc_total,
            tracks=tuple(
                ReleaseTrack(title=t.title, artist=t.artist if self.various else artist)
                for t in typed
            ),
        )

    @classmethod
    def of(cls, release: Release) -> Self:
        various = release.various
        return cls(
            album=release.title,
            artist="" if various else release.artist,
            year=release.date,
            disc_number=release.disc_number,
            disc_total=release.disc_total,
            various=various,
            tracks=tuple(
                TrackNames(title=t.title, artist=t.artist if various else "")
                for t in release.tracks
            ),
        )


class Found(Release):
    """One disc of a release that a search found. Its tracks aren't known yet."""

    track_count: int = 0
    fits: bool = False  # as many tracks as the disc in the drive
    format: str = ""  # such as "CD" or "Digital Media"
    folder: str | None = None  # in the library, if it may already hold this disc
