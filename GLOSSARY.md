# gwhipper

The words used in gwhipper's screens, documentation and code. gwhipper uses the
same terms as whipper and MusicBrainz, and never invents its own word for
something they already name.

## Music

**Release**:
One specific issue of an album, with its own country, date, label and barcode. It contains one or more **Mediums**.
_Avoid_: Edition, version, pressing

**Release group**:
All the **Releases** of the same album, taken together.
_Avoid_: Album (when the difference from a release matters)

**Barcode**:
The number that identifies a **Release** in shops. Many CDs also have it stored on the **Disc**, where the CD standard calls it the Media Catalog Number. MusicBrainz lists it for each release.
_Avoid_: UPC, EAN, MCN (on screens)

**Medium**:
One of the physical items in a **Release**, such as disc 2 of a two-CD set.
_Avoid_: Volume

**Disc**:
The physical CD in a **Drive**.
_Avoid_: Disk, media

**Disc ID**:
The code MusicBrainz uses to link a physical **Disc** to a **Release**.
_Avoid_: CD ID, fingerprint

## Ripping

**Drive**:
A physical CD, DVD or Blu-ray drive that can read audio CDs, recognized by its serial number wherever it is plugged in.
_Avoid_: CD drive (it may be a DVD or Blu-ray drive), device, burner, reader

**Rip**:
One attempt to copy a **Disc** to music files using one **Drive**.
_Avoid_: Job, task, import

**History**:
The record of every **Rip** that has ended. It holds no music, and removing something from it deletes no music.
_Avoid_: Library, archive, log (that is whipper's own text file about one rip)

**Failed rip**:
A **Rip** that stopped with a problem, or skipped a track. It is set aside until someone decides about it.
_Avoid_: Needs attention, error

**Interrupted rip**:
A **Rip** that was cut short from outside, because the **Drive** was unplugged or gwhipper was restarted. Set aside like a **Failed rip**.
_Avoid_: Paused, aborted

**Music library**:
The folder that finished **Rips** go to. It may already hold the user's other music.
_Avoid_: Collection, output folder

**Unknown disc**:
A **Disc** that is ripped without a **Release**. Someone enters its details by hand.
_Avoid_: Unidentified disc, untitled

**Pending**:
A finished **Rip** of an **Unknown disc** that still needs track titles, so it isn't in the **Music library** yet.
_Avoid_: Incomplete (that means missing tracks), unfinished

**AccurateRip**:
A shared database of other people's rips. A track is "accurate" when it is identical to theirs.
_Avoid_: Verified, perfect

**Max retries**:
How many times whipper tries a track before giving up on it.
_Avoid_: Attempts, tries

**Audio cache**:
The memory in which many **Drives** keep music that they have just read. whipper analyzes each drive to find out whether it can defeat the cache, so that reading a track again really reads the **Disc**.
_Avoid_: Buffer, caching behavior (on screens)

**Read offset**:
The fixed timing correction, in samples, that a **Drive** model needs for accurate **Rips**.
_Avoid_: Drive offset, correction
