/** All the text on the page, in one place so that it can be translated later. */

import { countryName } from "./countries";
import {
  ApiError,
  type AlertKind,
  type Arrangement,
  type CoverArt,
  type Disc,
  type Drive,
  type DriveState,
  type DriveType,
  type Eject,
  type Folder,
  type Highlight,
  type PatternProblem,
  type Reason,
  type Release,
  type Rip,
  type RipState,
  type Theme,
  type Track,
  type TrackState,
} from "./api";

export const stateWords: Record<DriveState, string> = {
  no_disc: "No disc",
  tray_open: "Tray open",
  reading: "Reading disc",
  disc_ready: "Disc ready",
  not_audio: "Not an audio CD",
  not_connected: "Not connected",
  cant_open: "Can't open",
};

export const stateHelp: Partial<Record<DriveState, string>> = {
  not_audio: "This disc has no music tracks that can be ripped.",
  not_connected: "Check its cable and power. Its settings are still saved.",
  cant_open:
    "gwhipper can see this drive but isn't allowed to use it. Check that the drive is listed in your Docker configuration, then restart gwhipper.",
};

/** Short enough for a card. The drive's settings show `stateHelp`. */
const cardHelp: Partial<Record<DriveState, string>> = {
  no_disc: "Insert an audio CD.",
  tray_open: "Insert an audio CD.",
  not_audio: "Swap it for an audio CD.",
  not_connected: "Check its cable and power.",
  cant_open: "Add it to your Docker configuration.",
};

export const themeWords: Record<Theme, string> = {
  dark: "Dark",
  light: "Light",
  device: "Match my device",
};

export const highlightWords: Record<Highlight, string> = {
  yellow: "Yellow",
  orange: "Orange",
  lime: "Lime",
  mint: "Mint",
  pink: "Pink",
};

export const typeWords: Record<DriveType, string> = {
  internal_full: "Internal, full-size (5.25-inch)",
  internal_slim: "Internal, slim",
  external_full: "External, full-size (5.25-inch)",
  external_slim: "External, slim",
};

export const offsetListUrl = "http://www.accuraterip.com/driveoffsets.htm";

/** AccurateRip lists the drives of these makers under another name. Its page says so. */
const accurateRipMakers: Record<string, string> = {
  "HL-DT-ST": "LG Electronics",
  MATSHITA: "Panasonic",
  JLMS: "Lite-ON",
};

export function makerOnAccurateRip(drive: Drive): string | undefined {
  return accurateRipMakers[drive.vendor.trim().toUpperCase()];
}

export function modelName(drive: Drive): string {
  return `${drive.vendor} ${drive.model}`.trim() || "Unknown model";
}

export function driveName(drive: Drive): string {
  return drive.name || modelName(drive);
}

/** Tells drives apart when their names don't. */
export function driveWhere(drive: Drive): string {
  if (drive.location) return drive.location;
  if (!drive.name && drive.serial) return `Serial number ${drive.serial}`;
  return drive.name ? modelName(drive) : (drive.device ?? "");
}

/** A drive's name, with its serial number if another drive has the same name. */
export function nameAmong(drive: Drive, drives: Drive[]): string {
  const name = driveName(drive);
  const shared = drives.some((other) => other.id !== drive.id && driveName(other) === name);
  const extra = drive.serial ?? drive.device;
  return shared && extra ? `${name} (${extra})` : name;
}

/** What the button that opens a drive's settings is called. */
export function actionWords(drive: Drive): string {
  if (drive.state === "cant_open") return "How to fix this";
  return drive.needs_setup && drive.state !== "not_connected" ? "Set up" : "Drive settings";
}

/** Whether someone still has to set the drive up. They may have left it for later. */
export const isUntouched = (drive: Drive) => drive.needs_setup && drive.state !== "not_connected";

/** Whether whipper is looking at how the drive handles its audio cache. */
export const isAnalyzing = (drive: Drive) => drive.analysis?.state === "running";

/** What was found about a drive's audio cache, for its settings. */
export function cacheWords(defeats: boolean | null): string {
  if (defeats === null) return "Not analyzed yet";
  return defeats ? "whipper can defeat it" : "whipper can't defeat it";
}

export const cacheHelp = (defeats: boolean) =>
  defeats
    ? "When it reads a track twice to check it, the second reading really comes from the disc."
    : "A track that was read twice may still have errors. Rely on AccurateRip's results for this drive.";

/** Is this drive waiting for a person? One that nobody has set up yet isn't: it may be left for later. */
export function needsYou(drive: Drive): boolean {
  if (isAnalyzing(drive)) return false;
  if (drive.rip) return isUndecided(drive.rip);
  if (drive.state === "not_connected") return false;
  if (drive.state === "cant_open") return true;
  if (drive.needs_setup) return false;
  if (drive.state === "not_audio") return true;
  return Boolean(drive.disc && (drive.disc.is_cdr || !["looking", "ready"].includes(discStatus(drive.disc))));
}

/** Whether a drive is busy with its disc: reading it, looking it up, ripping it or being analyzed. */
export function isWorking(drive: Drive): boolean {
  if (isAnalyzing(drive)) return true;
  if (drive.rip) return drive.rip.state === "ripping";
  return drive.state === "reading" || drive.disc?.lookup === "looking";
}

/** Whether whipper is done and nothing went wrong. */
export const isDone = (rip: Rip) => rip.state === "finished" || rip.state === "pending";

/** What someone still has to type, or null if nothing. */
export function missingNames(rip: Rip): "details" | "titles" | "artists" | null {
  if (!rip.details) return rip.state === "pending" ? "details" : null;
  const { tracks, various } = rip.details;
  if (tracks.some((t) => !t.title)) return "titles";
  return various && tracks.some((t) => !t.artist) ? "artists" : null;
}

export const addWords = { details: "Enter details", titles: "Add track titles", artists: "Add artists" };
const needWords = {
  details: "Needs an album name and artist",
  titles: "Needs track titles",
  artists: "Needs track artists",
};

/** How much of a pending album has been typed. */
export function enteredWords(rip: Rip): string {
  const missing = missingNames(rip);
  if (!rip.details || missing === "details") return needWords.details;
  if (!missing) return "Every title entered";
  const { tracks } = rip.details;
  const count = tracks.filter((t) => (missing === "titles" ? t.title : t.artist)).length;
  return count === 0 ? `No ${missing} entered` : `${count} of ${tracks.length} ${missing} entered`;
}

/** Whether every track was ripped. */
export const isWhole = (rip: Rip) =>
  rip.tracks.every((track) => track.state !== "waiting" && track.state !== "failed");

/** How many releases a search found. */
export function foundWords(count: number, more: boolean): string {
  if (count === 0) return "No releases found";
  if (more) return `The first ${count} releases found`;
  return `${plural(count, "release")} found`;
}

/** The day of a rip, such as "today" or "on March 4, 2026". */
export function dayWords(seconds: number, now = new Date()): string {
  const then = new Date(seconds * 1000);
  const midnight = (day: Date) => new Date(day.getFullYear(), day.getMonth(), day.getDate());
  const days = Math.round((midnight(now).getTime() - midnight(then).getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return `on ${then.toLocaleDateString("en", { dateStyle: "long" })}`;
}

/** The moment that a rip ended, such as "Today, 2:20 PM". */
export function momentWords(seconds: number, now = new Date()): string {
  const day = dayWords(seconds, now);
  if (day.startsWith("on ")) return day.slice(3);
  const time = new Date(seconds * 1000).toLocaleTimeString("en", { timeStyle: "short" });
  return `${day.charAt(0).toUpperCase()}${day.slice(1)}, ${time}`;
}

/** The full date and time of a rip. */
export const dateWords = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString("en", { dateStyle: "long", timeStyle: "short" });

export function minutesWords(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = plural(minutes % 60, "minute");
  if (!hours) return rest;
  return minutes % 60 ? `${plural(hours, "hour")} and ${rest}` : plural(hours, "hour");
}

export const resultWords: Record<Exclude<RipState, "ripping">, string> = {
  finished: "Finished",
  pending: "Pending",
  failed: "Failed",
  interrupted: "Interrupted",
  kept: "Kept anyway",
  deleted: "Deleted",
  canceled: "Canceled",
};

/** More about how a rip ended. */
export function resultHelp(rip: Rip): string {
  const missing = rip.tracks.filter((t) => t.state === "waiting" || t.state === "failed").length;
  const count = rip.tracks.length;
  if (rip.state === "finished") return outcomeWords(rip.tracks);
  if (rip.state === "pending") return enteredWords(rip);
  if (rip.state === "canceled") return `${count - missing} of ${plural(count, "track")} ripped`;
  if (rip.state === "kept" && missing) {
    return `${plural(missing, "track")} ${missing === 1 ? "is" : "are"} missing`;
  }
  return rip.reason ? reasonWords(rip) : "Someone deleted its files";
}

export const isUndecided = (rip: Rip) => rip.state === "failed" || rip.state === "interrupted";

/** What there is to say about a disc that isn't being ripped. */
export function discStatus(disc: Disc) {
  if (disc.lookup !== "found") return disc.lookup;
  if (disc.doubt) return "check";
  if (!disc.suggested) return "several";
  return alreadyHave(disc) ? "have" : "ready";
}

/** The release that would be ripped, if that is clear. */
export const suggested = (disc: Disc): Release | undefined =>
  disc.releases.find((release) => release.id === disc.suggested);

/** The library's folder for the release that would be ripped, if there is one. */
export function alreadyHave(disc: Disc): string | undefined {
  const only = suggested(disc);
  return only && disc.already_have[only.id];
}

const isSame = (a: Release, b: Release) => a.id === b.id && a.disc_number === b.disc_number;

/** Whether MusicBrainz links the disc to this one, rather than to another release of its album. */
export const isMatch = (disc: Disc, release: Release) =>
  disc.releases.some((match) => isSame(match, release));

/** The library's folder for one of the releases to choose from, if there is one. */
export function folderOf(disc: Disc, release: Release): string | undefined {
  if (isMatch(disc, release)) return disc.already_have[release.id];
  return disc.others?.find((other) => isSame(other, release))?.folder ?? undefined;
}

const discWords: Record<ReturnType<typeof discStatus>, string> = {
  looking: "Disc ready",
  ready: "Disc ready",
  have: "You may already have this",
  several: "Which release?",
  check: "Check the release",
  none: "No release matches",
  offline: "Can't look up disc",
  unreadable: "Can't read disc",
};

const ripWords: Record<RipState, string> = {
  ripping: "Ripping",
  finished: "Rip finished",
  pending: "Rip finished",
  failed: "Rip failed",
  interrupted: "Rip interrupted",
  kept: "Rip kept",
  deleted: "Rip deleted",
  canceled: "Rip canceled",
};

export const trackWords: Record<TrackState, string> = {
  waiting: "Waiting",
  ripping: "Ripping",
  ripped: "Ripped",
  failed: "Couldn't be read",
  accurate: "Accurate",
  no_match: "Doesn't match",
  not_in_database: "Not in the database",
};

export const ejectWords: Record<Eject, string> = {
  success: "Success",
  failure: "Failure",
  always: "Always",
  never: "Never",
};

export const coverArtWords: Record<CoverArt, string> = {
  complete: "Complete",
  file: "File",
  embed: "Embed",
  off: "Off",
};

export const goingWords = { stop: "Stop", go: "Keep going" };

/** What each choice does. */
export const goingHelp: Record<keyof typeof goingWords, string> = {
  stop: "Ends the rip there, so that you can clean the disc and try again.",
  go: "Skips that track and rips the rest.",
};

export const ejectHelp: Record<Eject, string> = {
  success: "Only after a successful rip. If a rip fails, the disc stays in.",
  failure: "Only after a failed rip.",
  always: "After every rip, successful or failed.",
  never: "The disc stays in until you take it out.",
};

export const coverArtHelp: Record<CoverArt, string> = {
  complete: "Saves an image file with the album, and puts the cover inside every track.",
  file: "Only saves an image file with the album.",
  embed: "Only puts the cover inside every track.",
  off: "Rips without a cover.",
};

export const alertWords: Record<AlertKind, [string, string]> = {
  started: ["A rip starts", "So that it shows on your phone while it runs."],
  finished: ["A rip finishes", "The drive is free for the next CD."],
  failed: ["A rip fails", "You decide what to do with it."],
  interrupted: ["A rip is interrupted", "For example, a drive was unplugged."],
  several_match: [
    "Several releases match",
    "Or the only one may not be yours. The rip waits until you choose.",
  ],
  none_match: ["No release matches", "The rip waits until you find the release or enter its details."],
  cdr: ["A disc is a CD-R", "The rip waits until you choose “Rip anyway”."],
  already_have: [
    "You may already have the album",
    "You can see the folder it found, rip it anyway or swap the disc.",
  ],
  disc_problem: ["A disc can't be used", "For example, it can't be read or looked up."],
  not_audio: ["A disc isn't an audio CD", "For example, a Blu-ray that another program reads."],
};

export const arrangementWords: Record<Arrangement, string> = {
  artist_album_year: "Artist, then album and year",
  artist_album: "Artist, then album",
  whipper: "whipper's own",
  custom: "Custom",
};

/** The same album in each arrangement. */
export const arrangementExamples: Record<Exclude<Arrangement, "custom">, string> = {
  artist_album_year: "Ida Vance/Paper Moons (2014)/01. First Light.flac",
  artist_album: "Ida Vance/Paper Moons/01. First Light.flac",
  whipper: "album/Ida Vance - Paper Moons/01. Ida Vance - First Light.flac",
};

export const previewWords = {
  album: "An album",
  several_discs: "One disc of several",
  compilation: "A compilation",
};

/** whipper's codes, in the words of its own documentation. */
export const albumCodes: [string, string][] = [
  ["%A", "release artist"],
  ["%S", "release artist, for sorting"],
  ["%D", "release title"],
  ["%d", "release title with disambiguation"],
  ["%c", "release disambiguation"],
  ["%y", "release year"],
  ["%N", "disc number"],
  ["%M", "number of discs"],
  ["%T", "disc title"],
  ["%C", "catalog number"],
  ["%B", "barcode"],
  ["%I", "MusicBrainz disc ID"],
  ["%R", "release type"],
  ["%r", "release type, in lowercase"],
  ["%x", "file extension, in lowercase"],
  ["%X", "file extension, in uppercase"],
];
export const trackCodes: [string, string][] = [
  ["%t", "track number"],
  ["%a", "track artist"],
  ["%s", "track artist, for sorting"],
  ["%n", "track title"],
];

export const patternWords: Record<PatternProblem, string> = {
  empty: "Enter a pattern.",
  unknown_code: "This has a code that can't be used here. Compare it with whipper's codes below.",
  bad_character: "This has a character that file names can't have.",
  bad_folder: "Every folder needs a name, and it can't start with a dot.",
  no_folders: "Folders belong in the pattern for the album folder.",
  needs_album: "Add %D, the release title. Otherwise different albums would share a folder.",
  needs_track: "Add %t, the track number. Otherwise tracks could get the same name.",
};

export function folderWords(folder: Folder): string {
  switch (folder.problem) {
    case "missing":
      return "Not found. Check the folder in your Docker configuration.";
    case "not_writable":
      return "gwhipper isn't allowed to write here. Check who owns the folder.";
    case "full":
      return `Not enough space: ${spaceWords(folder.free_bytes)} free. A rip needs 2 GB.`;
    default:
      return `Ready, ${spaceWords(folder.free_bytes)} free`;
  }
}

function spaceWords(bytes: number): string {
  const gigabytes = bytes / 1024 ** 3;
  return gigabytes < 10 ? `${gigabytes.toFixed(1)} GB` : `${Math.floor(gigabytes)} GB`;
}

export const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

/** Track lengths, such as 3:05. */
export function lengthWords(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export function discSize(count: number, seconds: number): string {
  return `${plural(count, "track")}, ${Math.round(seconds / 60)} min`;
}

/** "3", "3 and 9" or "3, 7 and 9". */
function listWords(numbers: number[]): string {
  if (numbers.length < 2) return numbers.join();
  return `${numbers.slice(0, -1).join(", ")} and ${numbers[numbers.length - 1]}`;
}

/** How a finished rip compares with AccurateRip. */
export function outcomeWords(tracks: Track[]): string {
  const count = (state: TrackState) => tracks.filter((t) => t.state === state).length;
  const accurate = count("accurate");
  const differ = count("no_match");
  if (accurate === tracks.length) return `All ${plural(accurate, "track")} accurate`;
  if (differ) return `${differ} of ${plural(tracks.length, "track")} ${differ === 1 ? "doesn't" : "don't"} match`;
  if (accurate) return `${accurate} of ${plural(tracks.length, "track")} accurate`;
  return "Not in the AccurateRip database";
}

/** Why a rip failed or was interrupted. */
export function reasonWords(rip: Rip): string {
  const failed = rip.tracks.filter((t) => t.state === "failed").map((t) => t.number);
  const some = failed.length > 2 ? `${failed.length} tracks` : null;
  const which = some ?? `${failed.length === 1 ? "Track" : "Tracks"} ${listWords(failed)}`;
  const words: Record<Reason, string> = {
    tracks_unreadable: `${which} couldn't be read`,
    reads_differ: `${which} read differently each time`,
    no_details: "whipper couldn't get this release from MusicBrainz",
    cant_move: "The files couldn't be moved",
    cant_name: "The files couldn't be named",
    whipper: "whipper stopped with an error",
    unplugged: "The drive was unplugged",
    restarted: "gwhipper was restarted",
  };
  return words[rip.reason ?? "whipper"];
}

/** whipper pauses between tracks. The next one counts as current, so that there always is one. */
/** Whether whipper has got to the tracks. Before that, it reads the table of contents. */
export const hasBegun = (rip: Rip) =>
  rip.current_track !== null || rip.tracks.some((t) => t.state !== "waiting");

function currentTrack(rip: Rip): number | undefined {
  if (rip.state !== "ripping" || !hasBegun(rip)) return undefined;
  return rip.current_track ?? rip.tracks.find((t) => t.state === "waiting")?.number;
}

export function shownTracks(rip: Rip): Track[] {
  const current = currentTrack(rip);
  return rip.tracks.map((t) => (t.number === current ? { ...t, state: "ripping" } : t));
}

/** How far a rip is, for its card. */
function progressWords(rip: Rip): { main: string; say: string } {
  const count = rip.tracks.length;
  if (!hasBegun(rip)) return { main: "Starting", say: "Reading the disc takes a few minutes" };
  const next = currentTrack(rip);
  if (next === undefined) return { main: "Almost done", say: "Checking AccurateRip" };
  const main = rip.minutes_left === null ? "Ripping" : `${rip.minutes_left} min left`;
  if (next === 0) return { main, say: "Ripping the hidden track" };
  const attempt = rip.attempt > 1 ? `, try ${rip.attempt}` : "";
  return { main, say: `Ripping track ${next} of ${count}${attempt}` };
}

/** A drive's news, for people who can't see it. Leaves out what changes all the time. */
export function spokenWords(drive: Drive): string {
  if (drive.rip?.state === "ripping") return ripWords.ripping;
  if (drive.rip) {
    const missing = drive.rip.state === "pending" && missingNames(drive.rip);
    const needs = missing ? `${needWords[missing]}. ` : "";
    return `${ripWords[drive.rip.state]}. ${needs}${afterRip(drive.state)}`;
  }
  if (drive.state !== "disc_ready" || !drive.disc) return stateWords[drive.state];
  return drive.disc.is_cdr ? "This is a CD-R" : discWords[discStatus(drive.disc)];
}

export function releaseFacts(release: Release): string {
  const packaging = [release.packaging, release.comment].filter(Boolean).join(", ");
  const origin = [release.date, release.countries.join(", ")].filter(Boolean).join(", ");
  return [origin, packaging].filter(Boolean).join(". ");
}

/** One line that shows that it's the wrong release. The most telling comes first, in case
 * the end is cut off. */
export function releaseLine(release: Release): string {
  const { disc_number, disc_total, comment, date, countries } = release;
  const disc = disc_total > 1 ? `Disc ${disc_number} of ${disc_total}` : "";
  const where = countries.length > 2 ? `${countries.length} countries` : countries.join(", ");
  const parts = [[disc, comment], [date, where]].map((words) => words.filter(Boolean).join(", "));
  return parts.filter(Boolean).join(". ");
}

export function waitingWords(count: number, drives: Drive[]): string {
  if (count === 0) {
    const connected = drives.filter((drive) => drive.state !== "not_connected");
    const isNew = connected.length > 0 && connected.every(isUntouched);
    return isNew ? "Set up a drive to start ripping" : "Nothing needs you right now";
  }
  return count === 1 ? "1 drive needs you" : `${count} drives need you`;
}

export function connectedWords(drives: Drive[]): string {
  const rips = drives.flatMap((d) => (d.rip?.state === "ripping" ? [d.rip] : []));
  if (rips.length > 0) {
    const soonest = Math.min(...rips.map((rip) => rip.minutes_left ?? Infinity));
    const next = rips.length === 1 ? "done" : "next one done";
    return `${rips.length} ripping${soonest < Infinity ? `, ${next} in ${soonest} min` : ""}`;
  }
  const count = drives.filter((d) => d.state !== "not_connected").length;
  const untouched = drives.filter(isUntouched).length;
  const words = count === 1 ? "1 drive connected" : `${count} drives connected`;
  return untouched ? `${words}, ${untouched} not set up` : words;
}

export interface CardWords {
  main: string;
  album?: string;
  artist?: string;
  /** What tells the release apart. */
  facts?: string;
  say?: string;
}

/** The most important thing to say about a drive, then the rest. */
const afterRip = (state: DriveState) =>
  state === "disc_ready" ? "Disc still in" : stateWords[state];

/** What the drive itself is doing, once its card shows how a rip ended. */
export function trayWords(drive: Drive): string | null {
  if (!drive.rip || drive.rip.state === "ripping") return null;
  const state = afterRip(drive.state);
  return isUndecided(drive.rip) && !drive.rip.disc_in
    ? `${state}. To retry, put the CD back in.`
    : state;
}

function doubtWords(disc: Disc): string {
  if (disc.doubt === "barcode") return "Barcode differs from the CD";
  if (disc.doubt === "others") {
    return disc.others?.length ? "The album has other releases" : "Can't check for other releases";
  }
  const from = disc.releases[0]?.countries.join(", ");
  return from ? `Released in ${from}` : "No country listed";
}

/** What to compare when someone has to choose a release. */
export function releaseHelp(disc: Disc): string {
  if (disc.others?.some((other) => disc.same_barcode.includes(other.id) && !isMatch(disc, other))) {
    return "The barcode that is stored on this disc belongs to another release of the album than the one that matches its disc ID. Compare them with the back of the case.";
  }
  if (disc.doubt === "barcode") {
    return "The only release that matches has a different barcode, so you may have another one. Compare it with the back of the case.";
  }
  if (disc.doubt === "country") {
    return "The only release that matches isn't from your preferred country, so you may have another one. Compare it with the back of the case.";
  }
  if (disc.doubt === "others") {
    return disc.others?.length
      ? "Only one release matches this disc, but the album has others, so you may have another one. Compare them with the back of the case."
      : "Only one release matches this disc, but the album may have others. Compare it with the back of the case.";
  }
  const count = disc.releases.length;
  const same = disc.releases.filter((release) => disc.same_barcode.includes(release.id)).length;
  if (count === 1 && same === 1) {
    return "Only one release on MusicBrainz matches this disc ID, and it has the barcode that is stored on the disc, so it's probably yours.";
  }
  if (count === 1) return "Only one release on MusicBrainz matches this disc ID, but yours may be another one. Compare it with the back of the case.";
  if (same === 1) {
    return `${count} releases on MusicBrainz match this disc. One has the barcode that is stored on it, but some CDs carry another release's barcode. Compare them with the back of the case.`;
  }
  if (same > 1) {
    return `${count} releases on MusicBrainz match this disc, and ${same} have the barcode that is stored on it. Compare those with the back of the case.`;
  }
  return `${count} releases on MusicBrainz match this disc. Compare them with the back of the case. The barcode and catalog number are the surest signs.`;
}

/** How the release of an automatic rip was chosen. */
export function chosenWords(rip: Rip): string {
  if (rip.chosen_by === "barcode") return "Release chosen automatically, by the CD's barcode.";
  if (rip.chosen_by === "country") {
    return `Release chosen automatically, by country: ${countryName(rip.country)}.`;
  }
  return rip.chosen_by ? "Release chosen automatically. It was the only match." : "";
}

/** What most of the releases are called, if several match the disc ID. */
export function commonAlbum(releases: Release[]) {
  const most = (names: string[]) => {
    const count = (name: string) => names.filter((other) => other === name).length;
    return names.reduce((best, name) => (count(name) > count(best) ? name : best), names[0] ?? "");
  };
  const titles = releases.map((release) => release.title);
  const album = most(titles);
  return {
    album,
    artist: most(releases.map((release) => release.artist)),
    differ: titles.some((title) => title !== album),
  };
}

/** Nobody has chosen yet, but the card can already say which CD it is. */
function undecidedAlbum(disc: Disc) {
  const { album, artist, differ } = commonAlbum(disc.releases);
  const size = discSize(disc.track_count, disc.seconds);
  return { album, artist, facts: differ ? `${size}. Titles differ` : size };
}

/** "Automatic" means that a rip starts when a disc is put in. */
export function cardWords(drive: Drive, automatic = false): CardWords {
  const { rip, disc } = drive;
  if (isAnalyzing(drive)) return { main: "Analyzing drive", say: "This can take a few minutes." };
  if (rip) {
    const album = { album: rip.title, artist: rip.artist };
    if (rip.state === "ripping") return { ...album, ...progressWords(rip) };
    const missing = missingNames(rip);
    if (rip.state === "pending") {
      return { ...album, main: ripWords.pending, say: missing ? needWords[missing] : "Pending" };
    }
    const say = rip.state === "finished" ? outcomeWords(rip.tracks) : reasonWords(rip);
    return { ...album, main: ripWords[rip.state], say };
  }
  const state = stateWords[drive.state];
  const working = drive.state !== "cant_open" && drive.state !== "not_connected";
  const only = disc && (disc.wanted ?? suggested(disc) ?? (disc.doubt ? disc.releases[0] : undefined));
  const album = only
    ? { album: only.title, artist: only.artist, facts: releaseLine(only) }
    : disc?.releases.length
      ? undecidedAlbum(disc)
      : undefined;
  if (drive.needs_setup && working) return { ...album, main: "Needs setup", say: state };
  if (automatic && (drive.state === "no_disc" || drive.state === "tray_open")) {
    return { main: state, say: "Insert an audio CD to rip it automatically." };
  }
  if (drive.state !== "disc_ready" || !disc) return { main: state, say: cardHelp[drive.state] };
  const have = alreadyHave(disc);
  if (disc.is_cdr) {
    const say = have ? "You may already have it, too" : "Often can't be verified";
    return { ...album, main: "This is a CD-R", say };
  }
  if (have) return { ...album, main: discWords.have };
  const status = discStatus(disc);
  const say = {
    looking: "Looking it up on MusicBrainz",
    ready: disc.checking_library
      ? "Checking your library"
      : discSize(disc.track_count, disc.seconds),
    have: "",
    several: `${disc.releases.length} releases match`,
    check: doubtWords(disc),
    none: discSize(disc.track_count, disc.seconds),
    offline: "Can't reach MusicBrainz",
    unreadable: "Clean it, or try another drive.",
  }[status];
  return { ...album, main: discWords[status], say };
}

export function showOffset(offset: number): string {
  return offset > 0 ? `+${offset}` : String(offset);
}

function waitWords(seconds: number): string {
  if (seconds < 90) return `${seconds} seconds`;
  return `${Math.ceil(seconds / 60)} minutes`;
}

export function errorWords(error: unknown, wrong = "That isn't right. Try again."): string {
  if (!(error instanceof ApiError)) return "Something went wrong. Try again.";
  switch (error.reason) {
    case "offline":
      return "Can't reach gwhipper. Check that it's running, then try again.";
    case "wrong":
      return wrong;
    case "too_many_tries":
      return `Too many wrong tries. Wait ${waitWords(error.seconds ?? 60)}, then try again.`;
    case "already_set_up":
      return "gwhipper is already set up. Reload this page to sign in.";
    case "sign_in_needed":
      return "You've been signed out. Reload this page to sign in again.";
    case "drive_not_found":
      return "That drive is no longer connected.";
    case "already_ripping":
      return "This drive is busy. Wait until it's done, or cancel what it's doing.";
    case "already_done":
      return "That's no longer possible, because the rip has already moved on.";
    case "cant_eject":
      return "The drive didn't open. Try its own button.";
    case "no_disc":
      return "That disc is no longer in the drive. Put it back and try again.";
    case "needs_setup":
      return "Set the drive's read offset first. Accurate rips need it.";
    case "tracks_differ":
      return "That release doesn't have as many tracks as this disc.";
    case "musicbrainz_unreachable":
      return "Can't reach MusicBrainz. Try again, or enter the details yourself.";
    case "needs_details":
      return "Enter the album and artist first.";
    case "choose_release":
      return "Several releases match this disc. Choose one first.";
    case "already_have":
      return "You may already have this album. “Show folder” on the drive's card says where.";
    case "bad_pattern":
      return "That pattern can't be used.";
    case "no_files":
      return "There are no files to keep, because no track was finished.";
    case "cant_move":
      return "The files couldn't be moved. Check the folders under Settings, Files.";
    case "cant_delete":
      return "The files couldn't be deleted. Check the folders under Settings, Files.";
    case "folder_missing":
      return "The folder for rips wasn't found. Check the folders under Settings, Files.";
    case "folder_not_writable":
      return "gwhipper isn't allowed to write to the folder for rips. Check the folders under Settings, Files.";
    case "folder_full":
      return "There isn't enough space for a rip. It needs 2 GB.";
    case "bad_address":
      return "That address isn't recognized. Compare it with the examples in Apprise's list.";
    case "alert_not_sent":
      return "The service didn't accept the alert. Check the address, or replace it.";
    case "other_site":
      return "gwhipper refused this because the page's address doesn't match its own. If you use a reverse proxy, make sure that it passes on the original Host header.";
    default:
      return "gwhipper couldn't do that. Try again.";
  }
}
