# Choose another release: design

Approved by the maintainer on 2026-12-24.

## Why

MusicBrainz can know a disc ID for only one release of an album, although the CD in the drive is
another one. gwhipper then shows "Disc ready" with the wrong release and offers no way to change
it. Real case: a 1998 CD without a stored barcode, whose disc ID was only listed for the 2005
deluxe edition. It was ripped with the wrong date, cover and disc number.

## Behavior

- **Card:** a CD with a match gets **Choose another release**, with or without automatic ripping.
- **Window:** the album's other releases that fit are listed with label, catalog number, barcode,
  date and country. The ones that match the disc ID are marked. Search, entering details and adding
  to MusicBrainz stay available.
- **Which ones fit:** those in the same release group, on a CD (or with no format listed) with as many tracks.
- **Automatic ripping:** if the only match isn't confirmed by the barcode and the album has other
  releases that fit, gwhipper waits and sends an alert.
- **Setting:** "Rip when the album has other releases" skips that. It is off at first.
- **MusicBrainz can't list them:** the card still works and offers search. An automatic rip waits,
  unless the setting is on.
- Several matches and barcode matches work as before.

## Approaches

| Approach | Trade-off |
|---|---|
| Look up the release group when it's needed (chosen) | One more request, only for automatic rips with a single match and when someone opens the window |
| Look it up for every CD | Simpler page, but every card waits longer and MusicBrainz gets more requests |
| Only link to the search | No new request, but people must type what gwhipper already knows, and automatic rips stay wrong |

## Not included

Changing anything on MusicBrainz, and retagging finished rips.
