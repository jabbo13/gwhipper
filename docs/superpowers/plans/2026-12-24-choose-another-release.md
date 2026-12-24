# Choose Another Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let people change the release that gwhipper picked, and stop automatic rips when the only match may be wrong.

**Architecture:** A new MusicBrainz request lists a release group. The result is kept on `Disc.others`, so the page gets it with the drive's other news. The rip itself uses the existing path for releases found by searching (`release_id` with `disc_number`).

**Tech Stack:** Python, FastAPI, pydantic, React, TypeScript, Playwright with axe-core.

**Spec:** `docs/superpowers/specs/2026-12-24-choose-another-release-design.md`

## Global Constraints

- MusicBrainz: at most one request per second, through `_ask`. No polling.
- WCAG 2.2 AA. Status never by color alone. Everything works by keyboard and screen reader.
- Say "release", never "edition" or "version", except in made-up MusicBrainz data.
- Nothing from a real person's setup in code, tests or documentation.
- Items keep their place on the card. No new dependency.

## Review Focus

- The disc is swapped while its other releases are being listed: the answer is dropped (Task 2).
- One release has two CDs that fit: both can be chosen, separately (Tasks 1 and 3).
- The release group has nothing else: the window says so, and an automatic rip starts (Tasks 2 and 3).
- MusicBrainz fails while the window is open: the match can still be ripped, and search works (Task 3).
- The stored barcode matches only an unlinked release: it is marked "Same as your CD" (Tasks 2 and 3).

---

### Task 1: List an album's other releases

**Files:** Modify `backend/gwhipper/metadata/model.py`, `metadata/musicbrainz.py`, `simulation.py`, `rips/manager.py` (protocol). Test `backend/tests/test_metadata.py`.

**Interfaces:**
- Produces: `Release.group: str = ""` (release group ID); `MusicBrainz.others(self, group: str, track_count: int) -> list[Found]`, also in `MusicBrainzLike` and `SimulatedMusicBrainz`; `DiscKind.OTHER_RELEASES = "other_releases"`.

- [ ] **Step 1: Failing tests** in `test_metadata.py`, with the file's fake client:
  - `test_other_releases`: asks `release?release-group=<id>` with `inc=artist-credits+labels+media+release-groups` and `limit=100`. For 13 tracks it keeps a 13-track "CD" and a medium without a format, and leaves out "Digital Media", "DVD-Video", "12\" Vinyl" and a 15-track CD.
  - `test_two_discs_that_fit`: a release with two 13-track CDs gives `disc_number` 1 and 2.
  - `test_an_invalid_group`: `others("../x", 13) == []` and nothing is asked.
- [ ] **Step 2:** Run `pytest tests/test_metadata.py` in `backend`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** Set `group` in `_read`. `others` checks the ID with `_ID`, reuses `_read_found`, keeps `fits` discs whose format is empty or contains "CD", and raises `LookupFailed` for a malformed answer, as `search` does.
- [ ] **Step 4: Simulate it.** `OTHER_RELEASES: [("Cellar Door", "Oren Vale", 9)]`: no barcode, the "remastered" entry of `_EDITIONS` linked, the other two unlinked. `make_disc` gives all releases of a title the same `group`. `SimulatedMusicBrainz.others` returns those in the group with the same number of tracks.
- [ ] **Step 5:** Run the file again. Expected: pass. Commit "List the other releases of an album".

### Task 2: Offer them, and hold automatic rips

**Files:** Modify `backend/gwhipper/rips/manager.py`, `rips/choosing.py`, `settings.py`, `api/rips.py`. Test `backend/tests/test_automatic.py`.

**Interfaces:**
- Consumes: `others`, `Release.group`, `DiscKind.OTHER_RELEASES`.
- Produces: `Disc.others: tuple[Found, ...] | None = None` (None means not listed yet, and matches are left out by ID); `Doubt.OTHERS = "others"`; `RipSettings.with_others: bool = False`; `RipManager.list_others(self, drive_id: str) -> None`; `POST /api/drives/{drive_id}/other-releases` (204, or refused with `musicbrainz_unreachable`).

- [ ] **Step 1: Failing tests** in `test_automatic.py`:
  - `test_the_album_has_other_releases`: automatic on, insert `other_releases`: `doubt == "others"`, `suggested is None`, alerts are `["Check the release"]`, no rip.
  - `test_rip_although_there_are_others`: with `with_others=True` it finishes with `chosen_by == "only_match"`.
  - `test_no_other_releases`: `one_match` still rips by itself.
  - `test_others_cant_be_listed`: `others` raises `LookupFailed`: same as the first test, with `others is None`. With `with_others=True` it rips.
  - `test_choosing_another_release`: automatic off: `suggested` is set. After the POST, `others` has two releases. Ripping one with `release_id` and `disc_number` finishes with that `release_id`.
  - `test_the_barcode_of_another_release`: an unlinked release with the stored barcode is in `same_barcode`.
  - `test_swapped_while_listing`: a new disc arrives during `others`: its `others` stays None.
- [ ] **Step 2:** Run `pytest tests/test_automatic.py`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** In `_look_up`, only with a `preference`, `ChosenBy.ONLY_MATCH`, no earlier failed rip and `with_others` off, ask for the others. Any, or `LookupFailed`, gives `Choice(doubt=Doubt.OTHERS)`. `list_others` does nothing if they are listed already, and drops the answer if the disc ID changed. `_tell_lookup` says "The album has other releases, so you may have another one." or, if they couldn't be listed, "gwhipper couldn't check for other releases of the album."
- [ ] **Step 4:** Run the file again. Expected: pass. Commit "Ask before ripping when the album has other releases".

### Task 3: The page

**Files:** Modify `frontend/src/api.ts`, `DriveCard.tsx`, `Dashboard.tsx`, `RipDialogs.tsx`, `words.ts`, `SettingsPage.tsx`, `Demo.tsx`. Test `frontend/e2e/automatic.spec.ts`, `ripping.spec.ts`.

**Interfaces:**
- Consumes: `disc.others`, doubt `"others"`, `with_others`, the POST from Task 2.
- Produces: `api.listOthers(driveId: string): Promise<void>`.

- [ ] **Step 1: Failing tests:**
  - `ripping.spec.ts`: insert `other_releases`, press "Choose another release" by keyboard, see the match marked "Matches your disc ID" and already selected, choose the US release, rip it, and the card shows it. axe finds nothing. Going to "Rip options" and back keeps the choice.
  - Same file: the POST fails: the window says "Can't list the album's other releases. You can still search." and "Rip this release" works.
  - Same file: `one_match`: the window says "MusicBrainz lists no other release of this album that fits this disc."
  - `automatic.spec.ts`: the switch "Rip when the album has other releases" is off, can be turned on, and is saved. With it off, the card says "Check the release" and "The album has other releases".
- [ ] **Step 2:** Run both files with Playwright. Expected: the new tests fail.
- [ ] **Step 3: Implement.** The card's "Choose another release" is a link-style button below the album, for `ready` and `have`, not when `disc.wanted` is set. The window lists the others in the same radio group, below the heading "Other releases of this album", and announces loading in a `role="status"`. Radio values are release ID plus disc number. Others start with `disc_number`, matches without it.
- [ ] **Step 4:** Run both files again. Expected: pass. Look at the card and window at phone and desktop width. Commit "Let people choose another release".

### Task 4: Documentation and the full check

**Files:** Modify `docs/specs/automatic-ripping.md`, `docs/specs/ripping.md`, `README.md`, and `DESIGN.md` if it lists card actions.

- [ ] **Step 1:** Add the new row, setting and card action to the specs, and one sentence to the README's "options for choosing a release" and "Automatic ripping".
- [ ] **Step 2:** Run `bash private/run-tests.sh` in the background. Expected: "ALL PASSED". Commit "Document choosing another release".
