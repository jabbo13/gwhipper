# Product

<!-- impeccable:product-schema 1 -->

What gwhipper is and who it is for. How it looks is in `DESIGN.md`.

## Platform

web

## Users

Someone at home with a stack of audio CDs to rip, a Linux machine and one or more
drives. They can follow Docker instructions and want accurate rips. They have
never used whipper, and may not know what a read offset or AccurateRip is.

They don't wait by the drives. They load them, walk away and do other things, and
come back when gwhipper tells them that something needs doing.

People who already know whipper are a secondary audience. They must be able to
get past the explanations and stay past them.

## Product Purpose

gwhipper makes whipper usable without a terminal, on several drives at once. It
succeeds when someone gets through a stack of discs with accurate, correctly
tagged files, and gives it attention only when it's needed.

## Positioning

- It runs whipper itself, so rips are whipper's rips, checked against AccurateRip.
- It rips on several drives at once, including identical ones.
- It guides people through what whipper leaves to them: setting up a drive, choosing
  the right release, and adding a missing one to MusicBrainz.

## Operating Context

The usual loop:

1. Load the drives, start the rips and leave.
2. An alert says what is needed and at which drive.
3. Go to the drives, probably with a phone in hand. Swap the disc or answer a
   question.
4. Leave again.

- A full rip takes about half an hour.
- The drives may be in another room, such as in a server rack.
- gwhipper is used on phones at the drives, and on computers elsewhere.

## Capabilities and Constraints

- **Built:** sign-in, drive setup, live drive status, ripping, choosing releases,
  automatic ripping, the history of rips, CDs that MusicBrainz doesn't recognize, failed and pending rips, playing tracks, album names, the music library and its warning, alerts
  and settings.
- **Next:** getting ready for the first release. No new features before it.
- **Later:** Discogs lookup.
- Designed around 1 to 8 drives. More must still work.
- Not a library manager. It never changes, moves or overwrites existing music.
- Uses whipper's and MusicBrainz's terms, as listed in `GLOSSARY.md`.
- English at first, with text kept in one place so that it can be translated.
- Agreed behavior is in `docs/specs/`.

**Undecided:** whether basic alerts move from milestone 6 to milestone 4, together
with ripping.

## Brand Commitments

- The name is "gwhipper", in lower case. In full: "Guided Whipper, an unofficial
  interface for whipper".
- It must never look official, or endorsed by the whipper team.
- There is no logo. The current browser icon is a placeholder.

## Evidence on Hand

- Simulated drives, for realistic screens without hardware.
- No testimonials, user numbers or reviews exist. Don't invent any.

## Product Principles

1. **What needs a person stands out, in place.** Drives that are getting on with it
   stay quiet. Nothing on the screen moves to get attention.
2. **Say which drive.** Alerts and screens use the same names and locations, so
   people can go straight to it.
3. **Everything done at the drives works on a phone.**
4. **Explain once, then get out of the way.** Introductions have a "Don't show this
   again" choice that is saved in gwhipper, so it applies on every device, and can
   be undone in settings. Short definitions stay one click away.
5. **Never hide a warning.** Warnings are not introductions, and can't be turned off
   that way.

## Accessibility & Inclusion

WCAG 2.2 AA. Every task works by keyboard and screen reader. Status is never shown
by color alone, and nothing relies on dragging or hovering. Automatic checks cover this;
the maintainer decided against testing by hand, and the README says so.
