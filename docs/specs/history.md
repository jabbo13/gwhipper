# History of rips: agreed behavior

Decisions from the interview about the history. It answers "what did I rip, when, and how did it
go?", even after a card was cleared or an album was moved. It is only a record. Anything that still
needs someone stays under **Failed rips** or **Pending**.

## The list

- It has every rip that has ended, newest first: finished, pending, failed, interrupted, kept
  anyway, canceled and deleted. A CD that was retried is listed once for each try.
- Each row has the cover, album, artist, date, drive and result. Everything else is in the window.
- People can search by album or artist, and choose one result. Both work together, and the page says
  how many rips match.
- It shows 50 rips at a time, with a **Show more** button.
- There is no filter for drives, and there are no statistics.

## One rip

Opening a rip shows the same window as **Show tracks**, with:

- the date, how long it took, the drive, and the folder that the files went to
- how the release was chosen, if the rip was automatic
- notes, such as that no cover art was found
- whipper's log, folded away, with a button to copy it
- play buttons, as long as the files are still where gwhipper put them. If they aren't, it says so.
  gwhipper only looks in that one folder, and only when someone opens the rip

Nothing here edits tags, renames files or deletes music.

## The log

- gwhipper keeps its own copy of whipper's log for each rip, so that it outlasts the files.
- Rips from before this feature have no copy. A rip that stopped early may not have a log, because
  whipper writes it at the end. Then the window shows the messages that gwhipper saved.

## Removing

- Rips stay until someone removes them, one at a time or all at once. gwhipper never does it by itself.
- Removing a rip removes the record and its log, never music. The confirmation says so. It also says
  that the "You may already have this" warning may miss an album whose folder was renamed.
- Rips that are running, or waiting under **Failed rips** or **Pending**, can't be removed here.
  Clearing the whole history leaves them.

## Smaller details

Not discussed with the maintainer one by one. All are easy to change.

| Topic | Choice |
|---|---|
| Place in the menu | **History**, between **Pending** and **Settings** |
| Menu on phones | The name "gwhipper" makes room for the fifth item |
| Rips that still need someone | Listed, with a link to the page where that happens |
| Missing cover art | A note in the window. No alert, and the result stays the same |
| A finished rip that is still on a drive's card | Removing it from the history clears the card, too |
| A pending album whose folder someone moved | No longer waits under **Pending**, so it can be removed |
| How long a rip took | Not shown for one that a restart interrupted, because nobody knows when it stopped |
| Search | Ignores capitals, accents and punctuation, and finds the words in any order |
| Dates | In the time zone of the person's browser |
| A search without matches | The page says so, and offers to clear the search |
| Secrets in the log | whipper's log has none. Like every page, the history needs sign-in |
