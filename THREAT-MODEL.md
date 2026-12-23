# Threat model: gwhipper
<!-- threat-model-format: 1 -->

Claude wrote this document as part of a security audit of gwhipper, using Cloudflare's
[security-audit skill](https://github.com/cloudflare/security-audit-skill). The layout and the labels, such as P1 and
W1, come from that skill. Cloudflare itself did not review gwhipper.

## System
gwhipper is a web interface for the whipper CD ripper. It runs as one Docker container on a home
Linux machine, with one admin password and no user accounts. A Python (FastAPI) server serves a React
page, starts one whipper process for each drive, keeps its data in SQLite, and moves finished rips into
a folder that may already hold the owner's music. It is meant for a home network, not the open internet.
Some people put a reverse proxy with HTTPS in front of it (assumed). Tests
and `docs/` don't ship. Demo mode ships, but is off by default.

## Principals
- P1 Website: any site that the owner opens in a browser that can also reach gwhipper. Controls:
  requests from that browser, and the DNS answers for its own name. Trusted for: nothing.
- P2 Network neighbor: another device on the home network, without the password. Controls: any HTTP
  request to the published port. Trusted for: nothing.
- P3 Data supplier: anyone who can edit MusicBrainz or the Cover Art Archive, or who made the CD.
  Controls: names, titles, dates, IDs, cover images, disc contents, and so parts of whipper's output and
  log. Trusted for: being shown and used as names and tags, nothing more.
- P4 Owner: knows the password. Trusted for: everything that the page offers. Not trusted for: reaching
  files outside the shared folders, or running programs.
- P5 Host administrator: writes the Docker configuration. Trusted for: everything.

## Assets
- A1 The existing music library: must never be changed, moved, overwritten or deleted.
- A2 The host and other containers: nothing beyond the listed drives and folders may be reached.
- A3 The admin password, sessions, and the setup code.
- A4 The address of the alert service, which often contains a token.
- A5 Finished and unfinished rips, and their records.

## Wanted
- W1 A path that lets P3 or P4 write, read, move or delete outside the folders that gwhipper made for a
  rip, or replace a file in the library. Where: S3, S4. Why: people share their real library.
- W2 Starting a program or adding options to whipper through a name, ID or setting. Where: S3.
- W3 P1 or P2 using anything private without the password, or taking over the first-time setup. Where: S1.
- W4 P1 acting through the owner's browser, also when sign-in is turned off. Where: S1.
- W5 The alert address, password or session token reaching a log, a reply or another service. Where: S1, S5.
- W6 Script from P3's data running in the page. Where: S2.
- W7 The container having more access to the host than it needs. Where: S6.
- W8 One request from P2, or data from P3, stopping gwhipper or all rips (assumed). Where: S1, S3.

## Not wanted
- N1 Anyone on the network can use gwhipper after the host administrator sets `GWHIPPER_DISABLE_LOGIN`.
  Reason: accepted, documented and shown in Settings. W4 still applies. Source: `docs/specs/foundation.md`.
- N2 No HTTPS in gwhipper itself. Reason: meant for a home network; stated openly. Source: `README.md`.
- N3 Passwords of 8 characters without further rules. Reason: owner's decision. Source: `docs/specs/foundation.md`.
- N4 Weaknesses that only P5's own configuration can cause. Reason: trusted principal.

## Validation
- V1 A finding names the principal, the request or data it controls, and the path to the harm.
- V2 A finding about names shows a value that passes `backend/gwhipper/library/names.py` and `Folders`.
- V3 Server tests run without network or drives: `uv run pytest` in `backend`.

## Surfaces
### S1 HTTP server and sign-in
- paths: `backend/gwhipper/api/**`, `backend/gwhipper/auth/**`, `backend/gwhipper/__main__.py`
- reached by: P1, P2, P4
- input: every part of a request
- invariants:
  - I1 Except health, status, setup, sign-in and the page's own files, every address needs a session.
    Enforced: `backend/gwhipper/api/app.py` `signed_in`.
  - I2 A request that changes something and comes from another site is refused. Enforced:
    `backend/gwhipper/api/protection.py` `from_another_site`.
  - I3 Only local names, addresses and allowed hosts are answered. Enforced:
    `backend/gwhipper/api/protection.py` `is_local_name`.
  - I4 Setup needs the one-time code from the container's log. Enforced:
    `backend/gwhipper/auth/service.py` `set_up`.
  - I5 Repeated wrong passwords and codes make the client wait, and wrong passwords from unknown devices
    are limited in total. A device that signed in before only waits for its own mistakes. Enforced:
    `backend/gwhipper/auth/service.py` `_Waits`, `_SharedTries`, `_is_known`.
  - I6 Only hashes of passwords (Argon2) and session tokens are stored, and changing the password ends
    every session. Enforced: `backend/gwhipper/auth/service.py` `_save_password`.
  - I15 A connection that doesn't finish asking for something is closed, and one address can only have so
    many. Enforced: `backend/gwhipper/api/connections.py` `LimitedConnection`.
- sinks: session creation, every action of the rip manager

### S2 The page
- paths: `frontend/src/**`, `frontend/index.html`
- reached by: P3, P4
- input: names, titles, folder names, whipper's messages and log
- invariants:
  - I7 Everything is shown as text by React, and scripts come only from gwhipper itself. Enforced:
    `backend/gwhipper/api/protection.py` `_HEADERS`.
- sinks: links and addresses built from data

### S3 Ripping and names
- paths: `backend/gwhipper/rips/**`, `backend/gwhipper/whipper/**`, `backend/gwhipper/library/**`, `backend/gwhipper/discs/**`, `backend/gwhipper/drives/**`
- reached by: P3, P4
- input: release details, typed details, naming patterns, whipper's output, disc contents
- invariants:
  - I8 whipper is started without a shell, from a fixed list of arguments. Enforced:
    `backend/gwhipper/whipper/command.py` `arguments`, `backend/gwhipper/whipper/process.py` `run_whipper`.
  - I9 A name can't leave the folder it belongs in. Enforced: `backend/gwhipper/library/names.py`
    `folder_name`, `backend/gwhipper/rips/folders.py` `_inside`.
  - I10 Moving a rip never replaces something that exists. Enforced:
    `backend/gwhipper/rips/folders.py` `_move`.
  - I11 Only folders that gwhipper made for a rip are deleted, never one in the library. Enforced:
    `backend/gwhipper/rips/folders.py` `delete`.
- sinks: file moves and deletion, process start, tag writing

### S4 Reading files for the player and the history
- paths: `backend/gwhipper/rips/folders.py`, `backend/gwhipper/api/history.py`, `backend/gwhipper/api/rips.py`
- reached by: P4
- input: rip and track numbers
- invariants:
  - I12 Only the tracks of a recorded rip are sent, from inside its own folder. Enforced:
    `backend/gwhipper/rips/folders.py` `track`.
- sinks: file responses

### S5 Requests to other services
- paths: `backend/gwhipper/metadata/**`, `backend/gwhipper/notify.py`
- reached by: P3, P4
- input: replies of MusicBrainz and the Cover Art Archive, the alert address
- invariants:
  - I13 A cover is a JPEG of at most 2 MB, asked for by a well-formed ID. Enforced:
    `backend/gwhipper/metadata/covers.py` `_fetch`.
  - I14 Alert services that act on this computer are switched off, and errors never contain the address.
    Enforced: `backend/gwhipper/notify.py` `_service`.
  - I16 The reply of an alert service is read up to 1 MB. Enforced: `backend/gwhipper/replies.py`
    `_limited_response`.
- sinks: outgoing requests, cover files

### S6 Container and build
- paths: `docker/Dockerfile`, `compose.example.yaml`, `.github/workflows/checks.yml`, `backend/pyproject.toml`, `frontend/package.json`
- reached by: P5
- input: base images, packages, whipper's source
- invariants:
  - I17 gwhipper runs as a normal user, with no extra privileges, a read-only system and no Docker
    socket. Enforced: `docker/Dockerfile` `USER`, `compose.example.yaml` `cap_drop`.
  - I18 Base images, whipper and locked packages are pinned. Enforced: `docker/Dockerfile`
    `WHIPPER_COMMIT`, `backend/uv.lock`, `frontend/package-lock.json`.
- sinks: the published image

## Global invariants
- G1 Secrets never appear in logs or replies, except the setup code in the container's log. Enforced:
  `backend/gwhipper/notify.py` `_service`.
