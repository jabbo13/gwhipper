/** All the text on the page, in one place so that it can be translated later. */

import { ApiError, type Drive, type DriveState, type DriveType } from "./api";

export const stateWords: Record<DriveState, { label: string; symbol: string }> = {
  no_disc: { label: "No disc", symbol: "○" },
  tray_open: { label: "Tray open", symbol: "△" },
  reading: { label: "Reading disc", symbol: "…" },
  disc_ready: { label: "Disc ready", symbol: "●" },
  not_audio: { label: "Not an audio CD", symbol: "✕" },
  not_connected: { label: "Not connected", symbol: "–" },
  cant_open: { label: "Can't open", symbol: "!" },
};

export const stateHelp: Partial<Record<DriveState, string>> = {
  not_audio: "This disc has no music tracks that can be ripped.",
  not_connected: "Check its cable and power. Its settings are still saved.",
  cant_open:
    "gwhipper can see this drive but isn't allowed to use it. Check that the drive is listed in your Docker configuration, then restart gwhipper.",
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
