# gwhipper

"Guided Whipper", an unofficial web interface for the whipper CD ripper. One
Docker container, for anyone with a Linux machine and a drive that
reads audio CDs.

Status: milestone 9 (first release: no new features before it). Rips, automatic ripping, MusicBrainz lookup
and search, typed details, the Pending page, failed rips, settings, alerts, album names and
the "You may already have this" warning and the history work. Discogs lookup is
on the roadmap for after the first release. Don't build it before then.

## Working with the maintainer

- The maintainer is not a developer. Explain decisions in plain language and
  define technical terms the first time they appear.
- Work on a branch. The maintainer approves every merge.
- The maintainer decides when anything becomes public and when the whipper team
  is contacted.

## Rules that don't bend

- **Build for the community.** Never assume one person's hardware, paths or
  workflow.
- **Use whipper's and MusicBrainz's terms** in screens, documentation and code, as
  listed in `GLOSSARY.md`. Never invent a replacement word.
- **Accessibility is a core requirement:** WCAG 2.2 AA. Every task works by
  keyboard and screen reader. Never show status by color alone, and never rely
  on dragging or hovering.
- **Security:** run as a normal user, never privileged, with no access to the
  Docker socket. Start whipper without a shell. Names from MusicBrainz, Discogs
  or users must not escape the output folders.
- **Secrets** never go in the repository, logs or chat. Never read
  `gwhipper.env`. Keep `gwhipper.sh` out of the repository.
- **Not a library manager.** gwhipper moves finished rips to a chosen folder, usually
  the user's music library. It may read folder names there, only to warn about an
  album that is already there. It never changes, moves or overwrites what is there.
- **License:** GPL-3.0-or-later. Check that new dependencies are compatible.

## Design decisions

- Stack: Python and FastAPI, React with TypeScript and Vite, SQLite,
  server-sent events, current Debian base image, pinned unreleased whipper (see
  `docs/adr/0001-use-a-pinned-unreleased-whipper.md`).
- Only `backend/gwhipper/whipper/` talks to whipper.
- Each rip gets its own temporary whipper settings file, because whipper stores
  drive settings by make, model and firmware, so identical drives collide.
- gwhipper looks up the CD itself and tells whipper which release to use. Don't
  depend on the wording of whipper's release prompts.
- MusicBrainz: at most one request per second, an identifying User-Agent, no
  polling.
- Identify drives by serial number, then by port. `/dev/sr0`-style names change.
- Simulated drives are built in for development, tests and demo mode.

## Which skill or tool to use

Superpowers runs the day-to-day process. Use the others only for the jobs below.

| Job | Use |
|---|---|
| Planning, building, test-first work, debugging, finishing | Superpowers |
| Questioning a design, glossary, decision records | Matt Pocock: `grill-with-docs`, `grilling`, `domain-modeling` |
| Code structure | Matt Pocock: `codebase-design`, and `improve-codebase-architecture` after large milestones |
| Look, wording, first-run experience | Impeccable |
| Accessibility | axe-core in the Playwright tests, and the Axe MCP server while building |
| Security | Cloudflare `security-audit` before beta and for risky changes |
| Browser testing | Playwright |
| Current library documentation | Context7 |
| Issues, pull requests, automated checks | GitHub MCP, or the `gh` command |

These skills are installed on the maintainer's PC and are not part of this
repository.

## Agent skills

### Issue tracker

Work is tracked in this repository's GitHub Issues. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the root. See `docs/agents/domain.md`.
