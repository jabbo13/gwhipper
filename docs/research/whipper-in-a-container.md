# Can whipper rip in a container with no special privileges?

**Yes.** Tested on 22 December 2026 with a small test image that is no longer
in the repository.

## Setup

- Ubuntu 26.04 host with Docker 29.10, and two USB LG BP60NB10 drives with the
  same firmware (1.02).
- The container ran as a non-root user with every capability dropped,
  `no-new-privileges`, a 2 GB memory limit and the host's `cdrom` group. Only
  the `/dev/sr*` devices and one output folder were shared with it. The
  `/dev/sg*` devices were not needed.
- Two store-bought CDs, with 12 and 11 tracks. Each was ripped once by whipper
  0.10.0 and once by `0.10.1.dev65+g71251a0`, two rips at a time.

## Results

| Question | Answer |
|---|---|
| Accurate rips? | All 46 tracks matched AccurateRip (highest confidence 48 and 19) |
| Same audio from both versions? | Yes, on all 23 tracks, with the same names and tags |
| Cover art embedded? | 0.10.0: no. Development code: yes, on all 11 tracks of the CD that had a cover online |
| Two drives at once? | Yes, with separate settings for each rip |
| Ejecting? | Works |
| Drive serial number and USB port? | Readable through `/sys` |
| Drive state (empty, open, loaded)? | Readable, without root |
| Time for a full rip | 30 to 35 minutes |

## What gwhipper must handle

- **Identical drives share one whipper settings entry**, so every rip needs its
  own settings folder.
- **The first scan is slow.** Show its progress, or the rip looks stuck.
- **whipper reported that it can't defeat the audio cache on these drives.** A
  second read may return remembered audio, so matching test and copy reads prove
  less. Explain this, and give AccurateRip matches more weight.
- **One CD can match several editions.** One of the test CDs matched a UK and a
  US edition, and only the US one had a cover online. Consider offering a cover
  from another edition.
- whipper looks for a drive even for `cd rip --help`, and fails without one.
- whipper logs a harmless warning when it can't close the tray of a slim drive.

## Not tested yet

- Any other drive model.
- Watching a drive notice a newly inserted CD.
- Damaged CDs, CDs missing from MusicBrainz, and cancelling a rip.
