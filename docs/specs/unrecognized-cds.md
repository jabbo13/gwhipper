# CDs that MusicBrainz doesn't recognize: agreed behavior

Decisions from the interview about unknown discs. Nobody should end up with folders of
unnamed files and no idea what they were.

## Before the rip

When no release matches, the CD can't be ripped until the album has at least a name and an
artist. "Rip as unknown disc" is gone. There are three ways:

1. **Find release** is the main button. People search MusicBrainz by barcode, or by artist
   and album. Releases with as many tracks as the CD come first. Choosing one starts the rip,
   with the release's names, tags and cover.
2. **Add to MusicBrainz** opens the page on MusicBrainz where a disc ID is added, with the CD's
   disc ID filled in. People choose the release there, or add a new one, with their own
   MusicBrainz account. gwhipper never asks for its password. Back in gwhipper, **Check again**
   looks the CD up once more.
3. **Enter details myself** opens a form.

Adding to MusicBrainz is optional and only offered before the rip. gwhipper looks again only
when someone presses the button, and never during or after the rip.

## Entering details

| Field | Needed before the rip |
|---|---|
| Album | Yes |
| Artist | Yes, unless each track has its own |
| Year | No |
| Disc number and number of discs | No. One disc unless changed |
| Each track has its own artist | No. Files the album under Various Artists, with an artist for each track |
| Track titles | No, they can follow later |

- A whole list of titles can be pasted at once: one line for each track. Numbers at the start
  are removed.
- There is no cover, label, catalog number or barcode. A custom naming pattern leaves out what
  isn't known.

## Pending

- An album with all its track titles goes to the music library after the rip.
- Any other waits in the `pending` folder and on the **Pending** page, below "Failed rips" in
  the menu. The menu item has no count and no highlight.
- There, people can play the tracks, add titles and change the details. Once every title is
  there and saved, gwhipper names and tags the files and moves the album to the library.
- **Move to library anyway** doesn't wait for the titles. Missing ones become whipper's
  "Unknown Track 5". The page says beforehand that gwhipper can't change the album after that.
- Titles can also be added while the CD is being ripped.

## Not included

- Discogs. It waits for a later version.
- Suggestions based on track lengths. Too complex.
- Another look at MusicBrainz during or after the rip.
- Your own MusicBrainz server, filtering by country, and FreeDB, which whipper has.

## Smaller details

Not discussed with the maintainer one by one. All are easy to change.

| Topic | Choice |
|---|---|
| MusicBrainz can't be reached | "Look up again" stays the main button. Details can be entered |
| Several releases match, but none is right | The same three ways are offered |
| A found release has another number of tracks | It is shown, but can't be chosen. In a release with several discs, only discs with as many tracks as the CD can be |
| "Rip finished" alert | Says so if the album still needs track titles |
| CD-R | What was found or typed is kept if whipper stops because of it. "Add to MusicBrainz" asks people not to add home-made discs, as MusicBrainz does |
| The album may already be in the library | The usual warning, once its name is known |
| Pressing Enter in a list of titles | Goes to the next one, so that nobody starts a rip halfway |
| Compilations | An album is complete once each track has a title and an artist |
| Rips without names from before | They move to Pending, and need an album and artist first |
| Failed rips | Keep their details for a retry. "Keep it anyway" sends one without all its titles to Pending |
| Deleting | Pending rips can be deleted, after a confirmation |

## How it fits whipper

whipper only uses a release that already has the CD's disc ID. For every other CD, whipper rips
without names, and gwhipper does afterwards what whipper would have done: write the same tags,
add the cover, and name the files. The cue sheet and playlist are changed to match. whipper's
log ends with a checksum, so gwhipper never changes it.
