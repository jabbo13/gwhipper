# Use a pinned, unreleased whipper

gwhipper builds whipper from its development code at commit
`71251a0b86dcb623301f572689a8e2b0b95643ad` (February 2026), not from the latest
release, 0.10.0 (2021), which Debian 13 packages. In our drive tests both
produced identical audio, file names and tags, but 0.10.0 did not embed the
cover art in the music files and the development code did.

## Considered options

- **Debian's 0.10.0 package:** the least to maintain, but it has the cover art
  bug and lacks about four years of other fixes.
- **Always the newest development code:** rejected, because an untested change
  could break ripping.

## Consequences

- We build whipper ourselves. Its other tools (cd-paranoia, cdrdao, flac, sox)
  still come from Debian.
- Moving to a newer commit or release is a deliberate change that must repeat
  the comparison in `docs/research/whipper-in-a-container.md`.
