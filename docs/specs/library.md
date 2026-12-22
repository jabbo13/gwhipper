# Music library: agreed behavior

Decisions from the music library interview. Most people will send their finished rips
straight to their music library, so the finished folder is treated as one.

## Folders

- The music library gets its own clearly labeled line in the example Docker
  configuration. A second line is for everything else: `working`, `failed` and
  `unknown`.
- Only finished rips reach the library, and failed rips that someone chooses to keep.
- gwhipper adds new folders to the library. It never changes, moves, overwrites or
  deletes what is already there.
- If the library has no line of its own, finished rips go to `finished`, next to the
  other folders, as before.

## Names

Settings, Files offers four ways to arrange albums. They only affect new rips.

| Choice | Example |
|---|---|
| **Artist, then album and year** (usual) | `Ida Vance/Paper Moons (2014)/01. First Light.flac` |
| **Artist, then album** | `Ida Vance/Paper Moons/01. First Light.flac` |
| **whipper's own** | `album/Ida Vance - Paper Moons/01. Ida Vance - First Light.flac` |
| **Custom** | A pattern for the folder and one for the files, in whipper's codes |

- The year is that of the chosen release, not of the original album.
- **Several discs:** each disc gets a folder inside the album's, such as
  `Paper Moons (2014)/Disc 2`. An album with one disc doesn't. Discs can be ripped in
  any order, and a later one joins the same album folder.
- **Compilations** go under `Various Artists`, with the artist in each file name, such
  as `01. Ida Vance - First Light.flac`.
- **Custom patterns** have a live preview. A pattern that can't work can't be saved, and
  the page says what is wrong. No pattern can put files outside the library.
- **Characters that Windows doesn't allow**, such as `?` and `:`, become `_`. A setting,
  on at first, controls this.
- A name that is taken gets a number, such as `Paper Moons (2014) (2)`, or `Disc 1 (2)`
  for one disc of several.

## "You may already have this"

gwhipper warns when either is true, whatever the edition or year:

1. It ripped this disc ID before, and the files are still in the library.
2. The library has a folder with the same artist and album name.

- Only folder names are read, never music files.
- Capital letters, punctuation, years, editions and notes such as `[FLAC]` don't matter.
  Both `Artist/Album` and `Artist - Album` are found.
- **Several discs:** having disc 1 doesn't cause a warning for disc 2. If the album's
  folder has no folders for its discs, gwhipper can't tell which discs are there, so it
  warns.
- The warning comes once the release is known. If several releases match, people choose
  first.
- The card is highlighted and shows the album. "Show folder", right below the warning, opens the folder's name,
  which would make the cards too tall. The main
  button is **Rip anyway**, which needs no further confirmation. Nothing is replaced.
- An alert is sent, with its own switch, on at first.
- Automatic ripping, once it exists, stops here and waits.
- It is only a warning. It can miss an album with an unusual folder name, or warn about
  another edition.

## Unknown discs

- They go to `unknown`, not to the library. The card says "Rip finished" and "Needs
  names". "Show tracks" says where the files are.
- Typing in the details comes with the MusicBrainz guide. gwhipper can then name and tag
  the files and move them to the library without ripping the disc again.

## Smaller details

Not discussed with the maintainer one by one. All are easy to change.

| Topic | Choice |
|---|---|
| No release date | The year is left out, together with the brackets or dash around it, in custom patterns too. whipper would write `0000` |
| Discs in a custom pattern | gwhipper adds the disc folder, unless the pattern already uses whipper's code for the disc number |
| Large libraries | Folder names are read in the background and remembered. If they aren't ready yet, the card says "Checking your library" and Rip still works |
| Library can't be read | The disc can still be ripped, without the warning. Settings, Files says what is wrong |
| Retry | Retrying a failed rip doesn't warn again |
| A CD-R of an album that is already there | The card says both. "Rip anyway" answers both |
| Demo mode | Pretend rips never go to the real library |
