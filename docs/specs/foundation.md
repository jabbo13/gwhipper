# Foundation: agreed behavior

Decisions from the milestone 2 interview. In progress.

## Drive setup

- A new drive appears on the dashboard by itself, marked "Needs setup".
- Its disc can be identified straight away, but ripping stays unavailable until
  the read offset is set.
- **First choice, as whipper's README advises:** the person looks up the drive model
  on AccurateRip's list and types in the offset. gwhipper shows the exact model and
  links to the list. whipper can then confirm that one number with a disc. This
  is recommended but can be skipped.
- **Fallback:** whipper searches its list of offsets, using a disc that is in the
  AccurateRip database. Its README calls this feature "quite primitive".
- If a disc is in the database but none of its tracks match, warn that the
  offset may be wrong.
- Name, location and type are optional and can be added later.

## Drives that aren't connected

- A drive that has been set up keeps its card and its place on the dashboard,
  dimmed and labeled "Not connected".
- Its name, location, read offset and history stay saved. It is recognized by
  serial number when it returns, even on a different port.
- It goes away only when someone chooses "Remove drive". Its past rips stay in
  the history.

## Interrupted rips

- A rip cut off by a restart or crash is marked "Interrupted" in the history and
  on the drive's card. gwhipper never restarts it by itself.
- "Start again" keeps the chosen release and settings, and begins at track 1.
  whipper cannot continue a partly finished rip: it has no saved results to
  check existing tracks against, so it rips them again.
- Unfinished files stay in the holding folder until the rip is started again or
  dismissed, and are then deleted. They never reach the music folder.

## Sharing drives with the container

- **Undecided.** "Any optical drive" (a Docker rule for type 11 devices, plus a
  read-only view of the host's `/dev`) lets gwhipper use a drive plugged in after
  it starts. It was agreed on condition that every other device stays blocked.
  The first test failed that condition: `/dev/net/tun` could be opened, because
  Docker's built-in rules allow it. See the `spike/drive-hotplug` branch.
- A second test covered the host's network device folder with an empty one. Then
  all 358 other devices stayed blocked. Even without the cover, gwhipper's user
  was refused when it tried to create a network interface. The cover may stop
  the container starting on a machine that has no `/dev/net` folder. That
  hasn't been tested.
- Until that is settled, each drive is listed in the Docker configuration.

## Chosen without the maintainer, to be reviewed

Made while building overnight on 22 December 2026. All are easy to change.

| Topic | Choice |
|---|---|
| Drive status words | No disc, Tray open, Reading disc, Disc ready, Not an audio CD, Not connected, Can't open |
| Drives nobody has set up | They leave the dashboard when unplugged, because there are no settings to keep |
| Read offset | Whole numbers from -5000 to +5000. It can be left empty, and the drive then still needs setup |
| Changing the password | Signs out every other browser within about 5 seconds |
| Addresses with sign-in off | Only local names and IP addresses work, unless `GWHIPPER_ALLOWED_HOSTS` lists others. This stops a hostile website from posing as gwhipper |
| Mistyped Docker settings | gwhipper refuses to start and names the setting, rather than guessing |
| Identical serial numbers | If two connected drives report the same one, they are told apart by port |
| How often drives are checked | Every 2 seconds |
| Password | At least 12 characters, no other rules |
| Staying signed in | 30 days, or until signing out |
| Wrong passwords | After 5 in a row, wait 30 seconds, doubling up to 15 minutes |
| Forgotten password | A command run in the container clears it and prints a new setup code |
| Turning sign-in off | `GWHIPPER_DISABLE_LOGIN=true` in the Docker configuration, with a permanent warning on every page |
| Changing a saved drive | Location notes up to 100 characters, names up to 60 |
