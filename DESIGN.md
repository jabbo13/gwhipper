---
name: gwhipper
description: Every drive is a disc in a fixed place, on medium plum.
colors:
  page: "#302342"
  card: "#433257"
  well: "#302342"
  text: "#f8f4fc"
  quiet: "#d0c1df"
  line: "#5f4b77"
  edge: "#ab95c4"
  accent: "#c39bf5"
  on-accent: "#24143a"
  ring: "#6d5487"
  bad: "#ffb4bb"
  rail: "#241935"
  rail-chosen: "#543d6e"
  rail-quiet: "#dccdea"
  page-light: "#f3f0f8"
  card-light: "#ffffff"
  well-light: "#eae4f2"
  text-light: "#28163a"
  quiet-light: "#5d4971"
  line-light: "#d2c6e0"
  edge-light: "#836d99"
  accent-light: "#6b3b9a"
  on-accent-light: "#ffffff"
  ring-light: "#c6b5d8"
  bad-light: "#a3182f"
  rail-light: "#3a1b52"
  rail-chosen-light: "#5e3a7e"
  hot-yellow: "#ffd54a"
  on-hot-yellow: "#2b2000"
  hot-ring-yellow: "#a07c0c"
  hot-well-yellow: "#ffedb0"
  hot-orange: "#ffac7d"
  on-hot-orange: "#2f1007"
  hot-ring-orange: "#b45322"
  hot-well-orange: "#ffd9c4"
  hot-lime: "#c5e65c"
  on-hot-lime: "#1b2600"
  hot-ring-lime: "#66800f"
  hot-well-lime: "#e7f6b9"
  hot-mint: "#72dfc0"
  on-hot-mint: "#04291f"
  hot-ring-mint: "#1c7d63"
  hot-well-mint: "#c9f5e8"
  hot-pink: "#ff9dbb"
  on-hot-pink: "#36071a"
  hot-ring-pink: "#b83c66"
  hot-well-pink: "#ffd9e5"
typography:
  page-title:
    fontFamily: "Archivo Variable, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.2
  headline:
    fontFamily: "Archivo Variable, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.25
  status:
    fontFamily: "Archivo Variable, system-ui, sans-serif"
    fontSize: "1.375rem"
    fontWeight: 700
    lineHeight: 1.2
  section-title:
    fontFamily: "Archivo Variable, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.2
  body:
    fontFamily: "Archivo Variable, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "Archivo Variable, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 650
    lineHeight: 1.45
  location:
    fontFamily: "Archivo Variable, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.45
rounded:
  control: "0.5rem"
  card: "0.75rem"
  round: "50%"
spacing:
  choice-gap: "0.625rem"
  grid-gap: "1rem"
  card-padding: "1.125rem"
  field-gap: "1.25rem"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.control}"
    padding: "0.5rem 1rem"
    height: "2.75rem"
  button:
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "0.5rem 1rem"
    height: "2.75rem"
  input:
    backgroundColor: "{colors.well}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "0.5rem 1rem"
    height: "2.75rem"
  drive-card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text}"
    rounded: "{rounded.card}"
    padding: "{spacing.card-padding}"
  drive-card-needs-someone:
    backgroundColor: "{colors.hot-lime}"
    textColor: "{colors.on-hot-lime}"
    rounded: "{rounded.card}"
    padding: "{spacing.card-padding}"
  drive-card-fault:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text}"
    rounded: "{rounded.card}"
    padding: "{spacing.card-padding}"
  drive-card-not-connected:
    backgroundColor: "{colors.page}"
    textColor: "{colors.text}"
    rounded: "{rounded.card}"
    padding: "{spacing.card-padding}"
  navigation-item:
    textColor: "{colors.rail-quiet}"
    rounded: "{rounded.control}"
    padding: "0.5rem 0.875rem"
    height: "2.75rem"
  navigation-item-chosen:
    backgroundColor: "{colors.rail-chosen}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
    padding: "0.5rem 0.875rem"
    height: "2.75rem"
  choice:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "0.5rem 1.125rem 0.5rem 0.875rem"
    height: "3rem"
---

# Design System: gwhipper

How gwhipper looks, and the rules that keep it that way. The list above holds the
exact values, for people and tools. The code is in `frontend/src/styles.css`. If
the two disagree, one of them has a mistake.

Sizes are in `rem`. One rem is the browser's normal text size, usually 16 pixels.

## Overview

**Creative North Star: "A disc for every drive"**

Every drive is a disc in a fixed place, inside a ring. Someone who comes back after
half an hour can look at the same spot, see which drive needs them, do the one
thing its card asks, and leave.

The look is calm: medium plum, lighter plum cards and lilac discs. One bright color
is kept for the moment a drive needs someone. A page should feel neither too empty
nor too busy, whether it shows 1 drive or 8.

**Key Characteristics:**

- Medium plum and dark by default
- One highlight color with one meaning
- Round discs and rings on flat, even cards
- Everything stays in its place
- Status is always in words

## Colors

Plums and lilacs, with one bright color held back for drives that need someone.
Values are given as dark theme, then light theme.

### Primary

- **Lilac** (`accent`, #c39bf5 / #6b3b9a): main buttons, a chosen option, a loaded disc,
  and the turning ring while a disc is read.

### Secondary

The highlight. Each choice is a set of four matching colors: the card, its text
(`on-hot`), its ring (`hot-ring`) and the face of an empty disc (`hot-well`). They are the
same in both themes.

| Choice | Card | Text | Ring | Disc |
|---|---|---|---|---|
| **Yellow** | #ffd54a | #2b2000 | #a07c0c | #ffedb0 |
| **Orange** | #ffac7d | #2f1007 | #b45322 | #ffd9c4 |
| **Lime** (default) | #c5e65c | #1b2600 | #66800f | #e7f6b9 |
| **Mint** | #72dfc0 | #04291f | #1c7d63 | #c9f5e8 |
| **Pink** | #ff9dbb | #36071a | #b83c66 | #ffd9e5 |

### Tertiary

- **Fault red** (`bad`, #ffb4bb / #a3182f): faults such as "Can't open", mistakes in a form,
  and the outline around the question before a drive is removed.

### Neutral

- **Plum page** (`page`, #302342 / #f3f0f8): the background.
- **Plum card** (`card`, #433257 / #ffffff): cards, pop-up windows and options.
- **Working violet** (#5c3a92 / #dccaf5): cards of drives that are busy.
- **Well** (`well`, #302342 / #eae4f2): text boxes and empty discs.
- **Deep plum** (`rail`, #241935 / #3a1b52): the navigation, and the disc side of the sign-in page.
  It is the darkest surface, and never the page itself.
- **Chosen plum** (`rail-chosen`, #543d6e / #5e3a7e): the current page in the navigation. The other
  items use **pale lilac** (`rail-quiet`, #dccdea in both themes).
- **Text** (`text`, #f8f4fc / #28163a) and **quiet text** (`quiet`, #d0c1df / #5d4971): quiet is for
  hints and locations, never for a status.
- **Edge** (`edge`, #ab95c4 / #836d99): borders of controls. **Line** (`line`, #5f4b77 / #d2c6e0):
  dividers. **Ring** (`ring`, #6d5487 / #c6b5d8): rings at rest.

### Named Rules

**The Medium Plum Rule.** gwhipper is dark by default, in medium plum, never near-black.
"Light" and "Match my device" are options in Settings.

**The One Meaning Rule.** The highlight color means one thing only: a drive needs someone.
Never use it for a button, a link, decoration or good news. The only other place it
appears is Settings, where the color is chosen and previewed.

**The Left for Later Rule.** A drive that nobody has set up looks idle and isn't counted, because
people may use their other drives first. Its card says "Needs setup" and has a "Set up" button.

**The Set Choice Rule.** Lime is the default. Yellow, orange, mint and pink are the options.
There is no free color picker, so that text always stays readable. A new option needs
all four colors and must pass the readability tests in both themes.

**The Separate Fault Rule.** A fault such as "Can't open" uses fault red on a normal card,
never the highlight. The line at the top of the page still counts it, because someone
has to fix it.

## Typography

**Display and Body Font:** Archivo, then the device's own font. It is included with
gwhipper, so nothing is loaded from another website. Digits all have the same width,
so numbers don't shift as they change. Commands to copy use the device's own
fixed-width font.

### Hierarchy

- **Page title** (700, 1.75rem, line height 1.2): "Settings", "Sign in".
- **Headline** (700, 1.5rem, line height 1.25): which drives need someone. 1.25rem on a phone.
- **Status** (700, 1.375rem, line height 1.2): the main words on a card. 2rem when there is
  only one drive.
- **Section title** (700, 1.25rem, line height 1.2): parts of a page, and pop-up windows.
- **Body** (400, 1rem, line height 1.45): everything else. Buttons use weight 600.
- **Label** (650, 1rem): drive names and the names of form fields.
- **Location** (400, 0.9375rem): the quiet line under a drive's name.

**The Status First Rule.** The largest words on a card say what is happening. The drive's
name is smaller.

## Layout

The navigation is a 12.5rem column on the left. In windows narrower than 48rem it
becomes a bar along the top. Settings is at most 48rem wide.

The drives are in one even grid, with a 1rem gap (0.75rem on a phone). The number of columns
depends on the number of drives and on the space beside the navigation:

| Space for the grid | 1 drive | 2 drives | 3, 5 or 6 | 4 | 7 or more |
|---|---|---|---|---|---|
| 60rem or more | 1 | 2 | 3 | 4 | 4 |
| Under 60rem | 1 | 2 | 3 | 2 | 3 |
| Under 46rem | 1 | 2 | 2 | 2 | 2 |
| Under 34rem | 1 | 1 | 1 | 1 | 1 |

Someone can choose 1 to 6 columns instead, in Settings. Windows that are too narrow for cards of
15rem show fewer.

With one or two drives, the disc grows and the words go beside it when there is room. A
single drive also shows its details, such as its read offset. That is how the page avoids
looking empty.

**The Fixed Place Rule.** Cards never move or change size by themselves. Each card keeps
room for its longest status, and the line at the top always takes the same space. A drive
that needs someone is marked where it is, never moved to the front. The grid is laid out
again only when a drive is added to the list or leaves it.

**The One Grid Rule.** All drives are in one even grid, in cards of equal size. They aren't
grouped by room or rack, because they are all connected to one machine. Location is only
a note on the card.

**The Setup Order Rule.** Drives that are set up come first, in the order chosen in
Settings, or else the order they were first saved. Drives nobody has set up come last. So a card moves once, when someone first
saves its settings.

## Elevation & Depth

Flat. There are no shadows. Cards stand out because they are lighter than the page, and
text boxes because they are darker than the card. Behind a pop-up window, the page is
covered with a see-through dark plum (`rgb(18 8 28 / 0.65)`).

## Shapes

- **Circles** are for discs, rings, color samples and option buttons.
- **Cards and pop-up windows** have gently rounded corners (0.75rem). **Buttons, boxes and
  options** are slightly tighter (0.5rem).
- **Control borders** are 1px. **Card outlines** are 2px, and carry meaning: see "Drive cards".
- **Icons** are simple outlines with round ends, drawn at 1.25rem. They always have words
  next to them.

## Components

### Buttons

Plain and easy to press, at least 2.75rem high.

- **Main:** lilac with dark text (white text in the light theme). On a highlighted card it uses
  the highlight's dark text color, with white text.
- **Normal:** see-through with a 1px border.
- **Quiet:** words without a border, for the less important buttons on a card. "Drive settings"
  has an icon when it is the only one.
- **Deletes something:** a 2px red border, and words that say what is deleted.
- **States:** the background shifts slightly under the pointer. A button that is waiting is
  faded to 60%. So is a button that needs a choice first, and its words say so: "Choose a release
  first". Pressing it goes to the choice. Keyboard focus is a 3px outline, 2px away from the button. The focus
  outline is the same for everything that can be used.

### Drive cards

The drive's name is at the top left, with its location or model below it, whatever the drive is doing.
Then the disc, the status, the album and the buttons. Every line about the status is together, with the
album and artist below them after a small space. The buttons are always at the bottom: at most one main
button, with one or two quiet ones below it. Long names end in "…" on the card. "Show
tracks" has them in full. After a rip, the last of the status lines says what the drive is doing now, such as
"Tray open" or "Disc still in". "Tray open" is bold, with a small drawing of an open
tray. The eject symbol is only for the
"Eject" button, at the right end of the main button's row. Without a main button, it has its word too. The cover stays. While a drive
is analyzed, "Analyzing drive" itself is the link to the window that explains it. Folders
never go on a card. They open in a dialog, so that cards stay short.

| Look | When | How it differs |
|---|---|---|
| Idle | Nothing is needed or happening, or nobody has set the drive up yet | Plum card, no outline |
| Working | Reading a disc, looking it up or ripping it | Violet card, brighter than the plum of an idle one. It turns back to plum when the work ends |
| Finished | A rip has finished, until its card is cleared or another disc goes in | Slightly lighter plum card with a lilac outline, a soft lilac glow behind the disc (never behind words) and a check mark on it. A ripple goes out from the ring twice, then it stays still. Quieter than the highlight, and never in its color |
| Needs someone | Choosing a release, a disc that can't be looked up, a CD-R, an album that may already be in the library, a failed or interrupted rip, or "Not an audio CD" | The whole card is the highlight color. In the light theme it also has a dark outline |
| Fault | "Can't open" | Normal card with a red outline, ring, icon and status |
| Not connected | "Not connected" | Page color, dashed outline and dashed ring |

**The Light Outline Rule.** In the light theme, a highlighted card also has a dark 2px
outline, because a bright color alone doesn't stand out enough on a pale page.

### The disc

The picture that makes gwhipper recognizable: a ring, a disc and a hub in the middle.

- **Disc ready:** a filled disc with two streaks of light.
- **Reading disc, looking it up on MusicBrainz, analyzing the drive, and a rip that hasn't got to its first
  track:** a filled disc, and a ring in twelve parts. A wave
  of light goes round it every 1.8 seconds. It stays still for people who have asked their device for
  less motion.
- **No disc:** an empty disc.
- **Someone must decide about the disc:** a question mark replaces the hub.
- **Known release:** its cover fills the disc.
- **During and after a rip:** the ring has one part for each track, all the same size. A
  finished track is lilac, and the track being ripped is white (dark in the light theme). On a
  highlighted card, finished tracks are dark and a failed track is red. During the rip, the current track
  pulses and the same wave passes over the finished ones, so the ring never looks stuck. Before the
  first track, three dots pulse after "Starting", too, and after "Loading" where a cover is on its way.
- **Other states:** an icon replaces the hub.

The disc is decoration. Screen readers skip it, because the words next to it say the same.

**The Words Rule.** Status is always in words too, never by color or picture alone.

### Text boxes

The label is above the box, then a hint if one is needed. A mistake shows a 2px red border, a
warning icon and a sentence that says how to fix it.

### Track lists

Each status has a word, and its own look. The track being ripped has the well color behind it, bold
text and a disc icon. Finished tracks have a lilac check mark, waiting ones quiet text and no icon,
and failed ones a red cross. Between two tracks, the next one counts as being ripped.

### Options

Used wherever there is one choice out of a few. All of them are visible. Each option is a small card with a round button and a
name. The chosen one has a 2px outline and a filled button. Color samples always have
their name beside them. When a choice needs explaining, one sentence below its name says what it does.
It is always visible, never only on hover.

A **switch** is a square box with a check mark, for something that is on or off. In "Rip
options", a choice that differs from the usual one says so, and offers to undo it.

### Explanations

A hint below a label is one or two short sentences. Anything longer goes behind an info button next to the
label, which opens it in place with a click or the keyboard, never by hovering.

### Introductions

A short explanation for people new to ripping, on the well color, inside the window where it
helps. "Don't show this again" is permanent. Settings can bring introductions back.

### Navigation

An icon and a word for each page. The current page has a lighter plum background and bolder
text. On a phone, the icon is above the word.

gwhipper's own icon is to the right of its name, above the pages. Phones have no room for either.

While a drive is ripping, the icon for Drives is a lilac disc that turns once every 2.4 seconds, on every
page. It stays still for people who have asked their device for less motion. Its changed shape and
color remain, and screen readers hear "Drives (ripping)".

### Pop-up windows

The plum card color, a 1px border, at most 38rem wide, or 52rem for the track list. Used for one
drive's settings, choosing a release, rip options, tracks, questions before something is lost, and
changing the password. Every one that can be dismissed without stopping a rip, an analysis or other
work has a small dismiss icon in the top right, in addition to a "Cancel" or other closing button at
the end. Both do the same. The icon stays in view with the title while the rest scrolls. It isn't
focused when a window opens, except in the wide ones, whose first control can be far down. A window
that was opened from another one has a button back to it, and what was typed is kept. "You may
already have this" is on the highlight color, and is said once, not again in the next window. Before
a drive is removed, the question appears in the same window, inside a red outline.

## Do's and Don'ts

### Do:

- **Do** keep the highlight color for drives that need someone.
- **Do** say every status in words.
- **Do** reserve space for text that comes and goes, so that nothing below it moves.
- **Do** check a new screen in both themes, with all five highlight colors, on a phone, and
  with 1, 2, 3 and 8 drives.
- **Do** make every control at least 2.75rem high, and usable by keyboard. Links inside text can be
  smaller.
- **Do** keep "Cancel" in the bottom row of a pop-up window, with the main button. Other ways to go on,
  such as "None of these?", are above that row, with a line between them.
- **Do** use the words in `GLOSSARY.md`.

### Don't:

- **Don't** move, sort or resize cards to get attention.
- **Don't** group drives by room, rack or status.
- **Don't** use the highlight for faults, or fault red for a drive that only needs a disc swapped.
- **Don't** make the page near-black.
- **Don't** add a free color picker.
- **Don't** add a count or a highlight to "Failed rips" or "Pending" in the navigation.
- **Don't** show invented history before that feature exists.
