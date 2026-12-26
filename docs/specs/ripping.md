# Ripping: agreed behavior

Decisions from the milestone 4 interview and the approved sketches.

## Identifying a disc

- When an audio CD goes in, gwhipper reads its table of contents and looks up its
  disc ID on MusicBrainz. No button is needed.
- **One release matches**, and its album has no others that fit: the card shows "Disc ready" with the album.
- Below the album and artist, one line tells the release apart: the disc's number if it is one of several,
  MusicBrainz's disambiguation, the date and the country. The window has the rest.
- **Choose another release**, below the album, is there whenever gwhipper has picked a release. The window
  marks what matches the disc ID and lists the album's other releases that fit the disc. gwhipper asks
  MusicBrainz for them when the window opens. If it can't be reached, people can still rip or search.
- **One matches, but its album has others that fit:** the card is highlighted and asks to check the release.
- **Several match:** the card is highlighted and asks "Which release?". It already names the album and
  artist that most of them have, with the CD's tracks and length. Nothing is selected at first. The list shows label, catalog number, barcode, date, country
  and packaging, to compare with the case.
- **None matches:** see [unrecognized-cds.md](unrecognized-cds.md), which replaces ripping it as an
  unknown disc.
- **MusicBrainz is busy:** gwhipper keeps trying for about a minute.
- **MusicBrainz can't be reached:** the card says so, and offers to look it up again
  or to enter its details.
- Automatic ripping and the barcode check: see [automatic-ripping.md](automatic-ripping.md).
- Discogs comes later.

## Starting

- One press on **Rip** starts it with the usual settings. **Rip options** changes
  settings for one rip, marks each change and can put the usual setting back. From
  there, people can go back to choose another release. Their options are kept.
- With automatic ripping on, putting a CD in starts it.
- A rip needs the drive's read offset, folders that gwhipper can write
  to, and 2 GB of free space.
- **CD-R:** gwhipper asks before ripping one. A setting skips the question.

## Analyzing a drive

- After someone saves a new drive's read offset, a second window asks for "a relatively popular CD
  that has a good chance of being in the AccurateRip database", as whipper's guide does, and
  runs `whipper drive analyze` with it. It finds out whether whipper can defeat the
  drive's audio cache.
- "Do this later" is possible, and a drive that was never analyzed can still rip. Its settings say "Not analyzed yet",
  and can start the analysis at any time.
- While that window waits for a CD, automatic ripping leaves the CD alone.
- The analysis goes on if the window is closed. The drive can't rip or eject until it ends.
- The answer is kept with the drive and written in the log of every rip, as "Defeat audio cache".
  It doesn't change how whipper rips.
- If the analysis fails, the last answer is kept and an alert is sent.

## Settings

| Setting | Usual | Choices |
|---|---|---|
| Max retries | 5 | 0 to 100. 0 means no limit |
| If a track can't be read | Stop | Stop, Keep going |
| Eject the disc | Success | Success, Failure, Always, Never |
| Cover art | Complete | Complete, File, Embed, Off |
| Rip CD-Rs without asking | Off | On, Off |

- Missing cover art is not a failure.
- **A release without a front cover** gets the one of its release group, in the files and on screen. whipper
  only looks for the release's own, so gwhipper adds it after the rip. A note under the picture says so
  wherever releases are compared or a rip's details are shown: "No release image. Image taken from
  release group." If the archive can't be reached, gwhipper doesn't guess.
- **While a cover is on its way**, "Loading..." is in its place. It stays empty only if there is none.
- With "Keep going", a rip that skipped a track still counts as failed.
- gwhipper ejects the disc itself. whipper's own "failure" choice doesn't eject
  after an unreadable track.

- A card has "Eject" whenever a disc is in, except while it is read, looked up or ripped. It works before a drive is set up, too. gwhipper only opens trays: most slim drives
  can only be closed by hand.

## During a rip

- The card shows the time left, the album and the track being ripped. The ring has
  one part for each track, all the same size.
- A finished track is called "Ripped". "Accurate" is only used once the whole
  rip is done, because that is when whipper checks AccurateRip.
- **Cancel** asks first, says plainly that every track ripped so far is deleted, and
  leaves the disc ready to rip again. A canceled rip isn't listed as failed.

## Afterwards

- **Finished:** the files move to the music library, or to the
  pending folder if the album still needs track titles. The card says how the
  tracks compare with AccurateRip: Accurate, Doesn't match, or Not in the
  database. All three count as finished. gwhipper doesn't suggest changing the read
  offset. The card stays until the next disc goes in, or until "Clear".
- **Failed or interrupted:** the files move to the failed folder. The card is
  highlighted until someone decides, or until a different disc goes in.
  - **Retry** (or **Start again** after an interruption) rips it again. It needs the disc in a drive.
  - **Keep it anyway** moves the files to where a finished rip would go. A setting,
    off at first, adds "(incomplete)" to the folder's name when tracks are missing.
  - **Delete** asks first.
- When a retry succeeds, the earlier failed copy of that CD is deleted. When it fails,
  both stay.
- **Failed rips** is a page in the menu that lists every one of these. The menu has no
  count or highlight. The dashboard never lists rips whose drives have moved on.
- A rip is interrupted when gwhipper restarts or the drive is unplugged. It never
  starts again by itself.

## Files

- Two folders are shared with the container: the music library, and one for everything
  else, with `working`, `failed` and `pending` inside it.
- Names, the music library and unknown discs: see [library.md](library.md).
- Nothing is ever overwritten. A name that is taken gets a number, such as
  "Album (2004) (2)".

## Alerts

- One alert service, given as an Apprise address. It is treated as a secret: never
  shown again, sent to the page, or written to the log. Alert types that act on
  the computer itself instead of the network, or that read its files, are refused.
- Nothing may be left waiting without an alert, because people don't watch the screen.
- Ten alerts, each with its own switch and all on at first: a rip starts, finishes,
  fails or is interrupted, several releases match, no release matches, a disc is a
  CD-R, the library may already have the album, a disc can't be used (for example, it
  can't be read or looked up), and a disc isn't an audio CD.
- The alert for a disc that isn't an audio CD is sent once, when the disc is put in.
- No alert for a canceled rip or for a disc that is ready.
- An alert that can't be sent never affects the rip.

## Following a rip

- During a rip, the card's button is "See rip progress". Afterwards it is "Show tracks".
- That window also has whipper's output, folded away at first: the last 500 lines, exactly as whipper
  printed them. The percentage that whipper keeps rewriting is one line of its own.
- It is fetched once a second, only while it is unfolded. It follows the newest line until someone
  scrolls up. Screen readers can read it, but it isn't announced.
- Names in it come from MusicBrainz, so it is only ever shown as plain text.
- gwhipper keeps the last 60 lines of a rip that has ended, next to whipper's log.

## Listening

- "Show tracks" can play the ripped tracks of a finished rip on a card, and of a failed or
  interrupted rip that waits for a decision. The browser plays whipper's FLAC files as they are.
- The browser only sends the rip and the track number. gwhipper finds the file itself, inside that
  rip's own folder.
- Once files are moved or renamed outside gwhipper, they can't be played.

## Dashboard order and introductions

- The number of columns can be set from 1 to 6, for example to match how drives sit in
  a rack. Narrow windows show fewer. "Automatic" depends on the number of drives.

- The order of the drives that are set up can be changed in Settings, with buttons or
  by dragging. New drives still come last.
- Short introductions explain releases and AccurateRip to newcomers. Each can be hidden
  for good with "Don't show this again", and Settings can bring them back.

## Smaller details chosen while building

Not discussed with the maintainer one by one. All are easy to change.

| Topic | Choice |
|---|---|
| Time left | Shown once enough has been read to estimate it. Based on this disc's speed so far |
| MusicBrainz limit | whipper also asks MusicBrainz, so gwhipper starts one rip at a time and waits until whipper's questions are done |
| Drive checks during a rip | gwhipper doesn't ask a drive for its state while whipper is using it. It only checks that it's still connected |
| Covers on screen | Fetched by gwhipper from the Cover Art Archive and kept, so that browsers contact only gwhipper |
| Demo mode | A pretend whipper prints the same messages and writes the same kind of log, so the real code is used |
