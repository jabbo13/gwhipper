# Foundation Implementation Plan

> **For agentic workers:** use superpowers:executing-plans. The maintainer asked
> for this to be built unattended overnight, without merging.

**Goal:** A container that people can sign in to, showing the live state of
simulated or real drives, with drive setup saved in a database.

**Architecture:** One FastAPI process serves a JSON API, a server-sent event
stream and the built React page. A monitor checks the drives every 2 seconds and
publishes changes. SQLite holds drives, sessions and settings.

**Tech stack:** Python 3.13, FastAPI, SQLite; React, TypeScript, Vite;
pytest, Playwright, axe-core.

**Spec:** `docs/specs/foundation.md`, `GLOSSARY.md`, `CLAUDE.md`

## Global constraints

- WCAG 2.2 AA. Status is never shown by color alone.
- Non-root, no extra privileges, no shell, no secrets in logs except the
  one-time setup code.
- whipper's and MusicBrainz's terms only.
- No visual design yet. That is milestone 3.
- No ripping, disc lookup or whipper calls yet. Those are milestones 4 and 5.

## Review focus

1. Two drives with the same serial number: both must appear, separately.
2. A drive without a serial number: recognized by port.
3. A drive the container may not open: say so, rather than showing "No disc".
4. A database made by a newer gwhipper: refuse to start, and change nothing.
5. Signing out or changing the password while the live page is open elsewhere:
   the live updates must stop there.

## Tasks

- [ ] **1. Drive detection** (`backend/gwhipper/drives/`): `DetectedDrive`,
  `DriveState`, `LinuxDetector(sys_dir, device_dir).detect()`,
  `SimulatedDetector` with `insert`, `eject`, `unplug`, `plug_in`. Tests use a
  fake `/sys` folder. Covers focus 1 to 3.
- [ ] **2. Database and saved drives** (`database.py`, `drives/store.py`):
  numbered migrations; add, update and remove drives. Covers focus 4.
- [ ] **3. Monitor** (`drives/monitor.py`): merges saved and detected drives,
  publishes a new snapshot only when something changed.
- [ ] **4. Sign-in** (`auth/`): one-time setup code, Argon2 password, sessions
  stored as hashes, waiting after wrong passwords, reset command.
- [ ] **5. API** (`api/`): setup, sign-in, drives, event stream; refuses requests
  from other websites; security headers. Covers focus 5.
- [ ] **6. Page** (`frontend/`): setup, sign-in, live drives, drive setup form.
- [ ] **7. Browser tests** (`frontend/e2e/`): the flows above against the real
  server with simulated drives, axe-core on every screen, keyboard only.
- [ ] **8. Container and checks** (`docker/`, `compose.example.yaml`,
  `.github/workflows/`): build, run under the real limits, run every test.
