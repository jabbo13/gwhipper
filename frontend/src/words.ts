/** All the text on the page, in one place so that it can be translated later. */

import {
  ApiError,
  type Drive,
  type DriveState,
  type DriveType,
  type Highlight,
  type Theme,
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

/** What a card's button is called. It always opens the drive's settings. */
export function actionWords(drive: Drive): string {
  if (drive.state === "cant_open") return "How to fix this";
  return drive.needs_setup && drive.state !== "not_connected" ? "Set up" : "Drive settings";
}

/** Is this drive waiting for a person? */
export function needsYou(drive: Drive): boolean {
  if (drive.state === "not_connected") return false;
  return drive.needs_setup || drive.state === "not_audio" || drive.state === "cant_open";
}

export function waitingWords(count: number, namesFollow: boolean): string {
  if (count === 0) return "Nothing needs you right now";
  const words = count === 1 ? "1 drive needs you" : `${count} drives need you`;
  return namesFollow ? `${words}:` : words;
}

export function connectedWords(drives: Drive[]): string {
  const count = drives.filter((d) => d.state !== "not_connected").length;
  return count === 1 ? "1 drive connected" : `${count} drives connected`;
}

/** The most important thing to say about a drive, then the rest. */
export function cardWords(drive: Drive): { main: string; state?: string; help?: string } {
  const state = stateWords[drive.state];
  const working = drive.state !== "cant_open" && drive.state !== "not_connected";
  if (drive.needs_setup && working) return { main: "Needs setup", state };
  return { main: state, help: cardHelp[drive.state] };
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
    case "other_site":
      return "gwhipper refused this because the page's address doesn't match its own. If you use a reverse proxy, make sure that it passes on the original Host header.";
    default:
      return "gwhipper couldn't do that. Try again.";
  }
}
