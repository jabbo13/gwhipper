# Automatic ripping: agreed behavior

Decisions from the interview about automatic ripping. It is for people with a stack of CDs, who
want to swap discs and only come to the screen when something needs them.

## Starting

- One switch, **Rip automatically**, turns it on for all drives. It is off at first. There is
  no switch for each drive, but the code should make it easy to add one.
- **Only putting a CD in starts a rip.** Turning the switch on, a restart, or a canceled rip whose
  disc is still inside never does. Those discs wait with the **Rip** button.
- The rip starts if the CD can only be one release, with the usual rip settings. Otherwise gwhipper asks.
- A CD whose last rip failed or was interrupted is ripped again when it is put back in. The rules
  are the same as for **Retry**.

## Which release

**gwhipper asks at first.** If several releases match the disc ID, or one does and its album has other
releases that fit, the card asks and an alert is sent. This is the same without automatic ripping. Releases
share disc IDs, MusicBrainz may know the disc ID for only some of them, and some CDs carry the barcode of
another release. Releases that fit are in the same release group, and have a CD with as many tracks as the
disc. If MusicBrainz can't list them, gwhipper asks, too.

**Let gwhipper choose the release** is a setting, off at first, with a warning that it can choose the wrong
one. The rest of this section is about what happens when it is on.

Many CDs have their barcode stored on the disc. gwhipper compares it with the barcodes that
MusicBrainz lists for the matching releases. If that doesn't settle it, the **preferred country**
can. It is one country, and nothing is chosen at first. The list starts with the likeliest ones: the
United States, the United Kingdom, Canada, Germany and Japan.

| What gwhipper finds | What it does |
|---|---|
| The barcode matches exactly one release | Rips it, whatever its country |
| The barcode matches several | Rips the one from the preferred country. If that doesn't leave exactly one, it asks |
| The barcode matches none | Asks |
| No barcode to compare, one release matches | Rips it. If it isn't from the preferred country, it asks |
| No barcode to compare, several match | Rips the one from the preferred country. If that doesn't leave exactly one, it asks |

- **Rip when the only match is from another country** is a setting, off at first. When it is on,
  gwhipper doesn't ask in that case.
- Everything else that stops a rip today still does: no match, a CD-R, and an album that may
  already be in the library.
- Asking always sends an alert.
- "Show tracks" says how the release of an automatic rip was chosen, because a country is a good
  guess and not proof.

## When automatic ripping is off

- If gwhipper may choose, the barcode check helps there, too. If the barcode matches exactly one release, the card shows
  "Disc ready" with it. Others can still be chosen.
- The list of releases says which ones have the CD's barcode.
- The preferred country is only used for automatic rips.

## MusicBrainz

gwhipper only reads from MusicBrainz. Automatic ripping never adds or changes anything there.

## Smaller details

Not discussed with the maintainer one by one. All are easy to change.

| Topic | Choice |
|---|---|
| The barcode matches none, and automatic ripping is off | The card asks to check the release, too, instead of showing "Disc ready" |
| Checking a single release | It is already selected in the window, so that one press rips it |
| "No barcode to compare" | The disc has none, the drive can't read it, or MusicBrainz lists none for any matching release. If it lists some, and none is the disc's, gwhipper asks |
| Comparing barcodes | Zeros at the start don't count. A barcode of only zeros, or whose last digit doesn't fit the others, is no barcode |
| A drive takes long to read the barcode | After 10 seconds gwhipper goes on without it |
| A drive loses sight of its disc for a moment, or is plugged in again | That doesn't count as putting a CD in |
| A rip can't start by itself, such as when the disk is full | An alert says so |
| Releases sold in several countries | Count for each country that MusicBrainz lists. "Europe" and "Worldwide" can be chosen, but only match releases listed that way |
| Cards of empty drives | Say that a CD will be ripped automatically |
| No alert service is set up | The setting says that nobody will be told when a rip needs an answer |
| Alerts | The switch for several matching releases also covers a release that needs a check |

## Tried on real drives

gwhipper asks the drive for the barcode with the same kind of request as for the table of contents,
while MusicBrainz is being asked. Three drives answered in 0.1 to 2.7 seconds, as the
container's normal user. Two of the three CDs had a barcode, and it matched MusicBrainz. The third gave only
zeros, which count as no barcode.
