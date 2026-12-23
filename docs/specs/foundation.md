# Foundation: agreed behavior

Decisions from the milestone 2 interview. In progress.

## Drive setup

- A new drive appears on the dashboard by itself, marked "Needs setup".
- Its disc can be identified straight away, but ripping stays unavailable until
  the read offset is set.
- **First choice, as whipper's README advises:** the person looks up the drive model
  on AccurateRip's list and types in the offset. gwhipper shows the model to
  search for and links to the list. AccurateRip lists HL-DT-ST drives as LG Electronics, MATSHITA as
  Panasonic and JLMS as Lite-ON, so gwhipper says that too. whipper can then confirm that one number with a disc. This
  is recommended but can be skipped.
- **Fallback:** whipper searches its list of offsets, using a disc that is in the
  AccurateRip database. Its README calls this feature "quite primitive".
- If a disc is in the database but none of its tracks match, warn that the
  offset may be wrong.
- Name, location and type are optional and can be added later.

## Drive status words

- No disc, Tray open, Reading disc, Disc ready, Not an audio CD, Not connected,
  Can't open. Ripping adds its own in milestone 4.

## The dashboard

- Every drive has a card in one even grid. All cards are the same size.
- Cards keep their places. A drive that needs someone is marked where it is, with
  the highlight color and words. It is never moved or grouped.
- Drives that are set up come first, in the order they were first saved. Drives that
  nobody has set up come last. Choosing the order comes in milestone 4.
- Drives aren't grouped by room or rack: they are all connected to one machine.
  Location is an optional note on the card.
- A line at the top says how many drives need someone. It doesn't name them,
  because their cards stand out. With a keyboard or screen reader, a button next to it leads to the first one.
- "Needs someone" means that a drive holds a disc that isn't an audio CD, or can't be opened. "Can't
  open" is a fault, so it looks different.
- A drive that nobody has set up is marked "Needs setup", but without the highlight, and isn't counted
  as needing someone. People may leave it for later. If no drive is set up, the line at the top says
  "Set up a drive to start ripping".

## Appearance

- The theme is dark by default. Light and "Match my device" can be chosen.
- The highlight color is lime by default. Yellow, orange, mint and pink can be chosen.
  There is no free choice of color, because every color must stay readable.
- Both are saved in gwhipper and apply to every browser, including the sign-in page.

## Drives that aren't connected

- A drive that has been set up keeps its card and its place on the dashboard,
  dimmed and labeled "Not connected".
- Its name, location, read offset and history stay saved. It is recognized by
  serial number when it returns, even on a different port.
- It goes away only when someone chooses "Remove drive". Its past rips stay in
  the history.
- A drive that nobody has set up leaves the dashboard when it's unplugged. Saving
  anything about it, even just a name, makes its card stay.

## Interrupted rips

- A rip cut off by a restart or crash is marked "Interrupted" in the history and
  on the drive's card. gwhipper never restarts it by itself.
- "Start again" keeps the chosen release and settings, and begins at track 1.
  whipper cannot continue a partly finished rip: it has no saved results to
  check existing tracks against, so it rips them again.
- Unfinished files stay in the holding folder until the rip is started again or
  dismissed, and are then deleted. They never reach the music folder.

## Sharing drives with the container

- Each drive is listed in the Docker configuration. gwhipper must be restarted
  after a drive is added or plugged back in.
- A drive that isn't listed shows "Can't open", with what to do about it.
- See `docs/adr/0002-list-each-drive-in-the-docker-configuration.md`.

## Sign-in

- Each browser stays signed in for 90 days, or until signing out.
- Passwords need at least 8 characters, with no other rules. How strong to make one
  is up to the person choosing it.
- After 5 wrong passwords in a row from one device, it must wait 30 seconds. The
  wait doubles with each further miss, up to 15 minutes.
- A browser that signed in before is recognized, and only its own mistakes make it
  wait. So nobody else can lock out the owner. A new password forgets the browsers.
- All others share 20 wrong passwords, plus one more every 5 minutes. Changing the
  address doesn't give more guesses.
- Behind a reverse proxy, everyone seems to have the proxy's address.
  `GWHIPPER_TRUSTED_PROXIES` lists the proxies that may say who is really asking.
- A forgotten password is cleared with a command run in the container. After a
  restart, the log shows a new setup code. Drives and settings are kept.
- There is no environment variable for the password: it would sit in readable text
  in the Docker configuration.
- Only local names and IP addresses work, unless `GWHIPPER_ALLOWED_HOSTS` lists
  others. This stops a hostile website from posing as gwhipper.

## Smaller details chosen while building

Not discussed with the maintainer one by one. All are easy to change.

| Topic | Choice |
|---|---|
| Read offset | Whole numbers from -5000 to +5000. The screen asks for the plus or minus sign, and a number without one counts as plus. It can be left empty, and the drive then still needs setup |
| Changing the password | Signs out every other browser within about 5 seconds |
| Mistyped Docker settings | gwhipper refuses to start and names the setting, rather than guessing |
| Identical serial numbers | If two connected drives report the same one, they are told apart by port |
| How often drives are checked | Every 2 seconds |
| Turning sign-in off | `GWHIPPER_DISABLE_LOGIN=true` in the Docker configuration, with a permanent warning in Settings |
| Changing a saved drive | Location notes up to 100 characters, names up to 60 |
