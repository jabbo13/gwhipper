# Choose another release: design

Approved by the maintainer on 2026-12-24. Changed the same day, after a second CD: see "Asking is the default".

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
- **MusicBrainz can't list them:** the card still works and offers search. An automatic rip waits,
  unless gwhipper may choose the release.

## Asking is the default

A 2018 CD, sold on its own, had the barcode of a 21-disc box set stored on it. Five releases share its
disc ID, and only the box set has that barcode, so gwhipper took the box set. A barcode on the disc
is no proof.

- gwhipper asks whenever a CD could be more than one release, with or without automatic ripping: if several
  match the disc ID, or if one does and its album has others that fit. A matching barcode is
  shown, but doesn't decide.
- **Let gwhipper choose the release** is a setting, off at first, with a warning that it can choose the
  wrong one. It then uses the barcode and the preferred country, and trusts a single match.
- The card has a line with the disc's number in a set, the disambiguation, the date and the country.
- This needs one more request for every CD with a single match.

## Approaches

| Approach | Trade-off |
|---|---|
| Look up the release group only for automatic rips and when someone opens the window (first choice) | Fewest requests, but a CD that is ripped by hand can still get the wrong release |
| Look it up for every CD with a single match (chosen, now that asking is the default) | Such a card waits a second or two longer |
| Only link to the search | No new request, but people must type what gwhipper already knows, and automatic rips stay wrong |

## Not included

Changing anything on MusicBrainz, and retagging finished rips.
