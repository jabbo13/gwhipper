/** Everything the page asks of the server. */

export type DriveState =
  | "no_disc"
  | "tray_open"
  | "reading"
  | "disc_ready"
  | "not_audio"
  | "not_connected"
  | "cant_open";

export type DriveType = "internal_full" | "internal_slim" | "external_full" | "external_slim";

export interface DriveSettings {
  name: string;
  location: string;
  type: DriveType | null;
  read_offset: number | null;
}

export interface Drive extends DriveSettings {
  id: string;
  device: string | null;
  vendor: string;
  model: string;
  revision: string;
  serial: string | null;
  port: string;
  state: DriveState;
  saved: boolean;
  needs_setup: boolean;
  /** Whether whipper can defeat its audio cache. null until it was analyzed. */
  defeats_cache: boolean | null;
  /** The last analysis since gwhipper started. */
  analysis: { number: number; state: "running" | "done" | "failed" | "canceled" } | null;
  disc: Disc | null;
  rip: Rip | null;
}

export interface Release {
  id: string;
  /** The ID of its release group: all releases of the album. */
  group: string;
  title: string;
  artist: string;
  date: string;
  countries: string[];
  labels: string[];
  catalog_numbers: string[];
  barcode: string;
  packaging: string;
  comment: string;
  disc_number: number;
  disc_total: number;
}

export interface Disc {
  id: string;
  track_count: number;
  seconds: number;
  lookup: "looking" | "found" | "none" | "offline" | "unreadable";
  releases: Release[];
  is_cdr: boolean;
  /** The folder in the library that may already hold a release, by its ID. */
  already_have: Record<string, string>;
  checking_library: boolean;
  /** MusicBrainz's page for adding this disc's ID. */
  attach_address: string;
  /** What someone found or typed before whipper refused the CD-R. */
  wanted: Release | null;
  /** Stored on the disc. Empty if there is none. */
  barcode: string;
  /** The IDs of the releases that have it, too. */
  same_barcode: string[];
  /** The ID of the release to rip, if that is clear. */
  suggested: string | null;
  /** Why someone should check the only release that matches. */
  doubt: "barcode" | "country" | "others" | null;
  /** The album's other releases that the disc could be. Null if they aren't listed yet. */
  others: Found[] | null;
}

/** One disc of a release that a search found. */
export interface Found extends Release {
  track_count: number;
  /** Whether it has as many tracks as the disc in the drive. */
  fits: boolean;
  format: string;
  /** In the library, if it may already hold this disc. */
  folder: string | null;
}

export interface SearchWords {
  barcode: string;
  artist: string;
  album: string;
}

/** What someone typed about a CD that MusicBrainz doesn't recognize. */
export interface Details {
  album: string;
  artist: string;
  year: string;
  disc_number: number;
  disc_total: number;
  various: boolean;
  tracks: { title: string; artist: string }[];
}

export type Eject = "success" | "failure" | "always" | "never";
export type CoverArt = "complete" | "file" | "embed" | "off";

export interface RipOptions {
  max_retries: number;
  keep_going: boolean;
  eject: Eject;
  cover_art: CoverArt;
}

export type TrackState =
  | "waiting"
  | "ripping"
  | "ripped"
  | "failed"
  | "accurate"
  | "no_match"
  | "not_in_database";

export interface Track {
  number: number;
  title: string;
  artist: string;
  seconds: number;
  state: TrackState;
}

export type Reason =
  | "tracks_unreadable"
  | "reads_differ"
  | "no_details"
  | "cant_move"
  | "cant_name"
  | "whipper"
  | "unplugged"
  | "restarted";

/** The last three are only in the history. */
export type RipState =
  | "ripping"
  | "finished"
  | "pending"
  | "failed"
  | "interrupted"
  | "kept"
  | "deleted"
  | "canceled";

export interface Rip {
  id: number;
  state: RipState;
  drive_name: string;
  disc_id: string;
  release_id: string | null;
  release_group: string;
  title: string;
  artist: string;
  tracks: Track[];
  options: RipOptions;
  reason: Reason | null;
  messages: string[];
  has_files: boolean;
  /** In seconds since 1970. */
  ended_at: number | null;
  details: Details | null;
  /** How an automatic rip got its release. */
  chosen_by: "barcode" | "country" | "only_match" | null;
  /** The code of the country that decided. */
  country: string;
  disc_in: string | null;
  current_track: number | null;
  attempt: number;
  minutes_left: number | null;
}

/** A rip that has ended. */
export interface HistoryRip extends Rip {
  /** It still needs someone, on the Failed rips or Pending page. */
  waiting: boolean;
}

export interface History {
  rips: HistoryRip[];
  matching: number;
  removable: number;
  waiting: number;
}

export interface HistoryDetails {
  rip: HistoryRip;
  /** How long it took. */
  minutes: number | null;
  folder: string | null;
  /** Whether there are tracks to listen to. */
  has_tracks: boolean;
  no_cover: boolean;
  log: string | null;
}

export interface StartRip {
  release_id?: string;
  /** Only for a release that doesn't match the disc ID. */
  disc_number?: number;
  details?: Details;
  allow_cdr?: boolean;
  already_have?: boolean;
  options?: RipOptions;
}

export interface RipSettings {
  options: RipOptions;
  cdr_without_asking: boolean;
  automatic: boolean;
  /** A two-letter code, or empty for no preference. */
  country: string;
  other_country: boolean;
  /** Whether gwhipper may choose between the releases that a disc could be. */
  pick_release: boolean;
  mark_incomplete: boolean;
}

export type AlertKind =
  | "started"
  | "finished"
  | "failed"
  | "interrupted"
  | "several_match"
  | "none_match"
  | "cdr"
  | "already_have"
  | "disc_problem"
  | "not_audio";
export type AlertSwitches = Record<AlertKind, boolean>;
export type Introduction = "releases" | "accuraterip";

export interface DashboardLook {
  /** At most this many drives side by side. null lets the page decide. */
  columns: number | null;
}

export type Arrangement = "artist_album_year" | "artist_album" | "whipper" | "custom";

export interface Naming {
  arrangement: Arrangement;
  /** The custom patterns, in whipper's codes. */
  folder: string;
  files: string;
  windows_names: boolean;
}

export type PatternProblem =
  | "empty"
  | "unknown_code"
  | "bad_character"
  | "bad_folder"
  | "no_folders"
  | "needs_album"
  | "needs_track";

export interface NamesPreview {
  problem: { field: "folder" | "files"; problem: PatternProblem } | null;
  examples: Partial<Record<"album" | "several_discs" | "compilation", string>>;
}

export interface Settings {
  ripping: RipSettings;
  alerts: AlertSwitches;
  alert_service: string | null;
  hidden_introductions: Introduction[];
  dashboard: DashboardLook;
  naming: Naming;
}

export interface Folder {
  path: string;
  problem: "missing" | "not_writable" | "full" | null;
  free_bytes: number;
}

export type Folders = Record<"library" | "failed" | "pending", Folder>;

export type Theme = "dark" | "light" | "device";
export type Highlight = "yellow" | "orange" | "lime" | "mint" | "pink";

export interface Appearance {
  theme: Theme;
  highlight: Highlight;
}

export interface Status {
  setup_needed: boolean;
  signed_in: boolean;
  login_disabled: boolean;
  simulated: boolean;
  min_password: number;
  appearance: Appearance;
}

export type SimulatedAction =
  | "one_match"
  | "several"
  | "unknown"
  | "cdr"
  | "scratched"
  | "offline"
  | "same_barcode"
  | "other_barcode"
  | "other_releases"
  | "insert-again"
  | "insert-data"
  | "add-to-musicbrainz"
  | "open"
  | "close"
  | "unplug"
  | "plug";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly reason: string,
    readonly seconds: number | null = null,
    /** The folder in the library that this is about. */
    readonly folder: string | null = null,
  ) {
    super(reason);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? null : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "offline");
  }
  if (!reply.ok) {
    const details = await reply.json().catch(() => ({}));
    const reason = typeof details.detail === "string" ? details.detail : "invalid";
    throw new ApiError(reply.status, reason, details.seconds ?? null, details.folder ?? null);
  }
  return reply.status === 204 ? (undefined as T) : reply.json();
}

export const api = {
  status: () => request<Status>("GET", "/status"),
  setUp: (code: string, password: string) =>
    request<void>("POST", "/setup", { code, password }),
  signIn: (password: string) => request<void>("POST", "/sign-in", { password }),
  signOut: () => request<void>("POST", "/sign-out"),
  changePassword: (current: string, next: string) =>
    request<void>("POST", "/password", { current, new: next }),
  saveAppearance: (appearance: Appearance) => request<void>("PUT", "/appearance", appearance),
  saveDrive: (id: string, settings: DriveSettings) =>
    request<Drive>("PUT", `/drives/${id}`, settings),
  removeDrive: (id: string) => request<void>("DELETE", `/drives/${id}`),
  orderDrives: (drives: string[]) => request<void>("PUT", "/drive-order", { drives }),
  startRip: (driveId: string, rip: StartRip) =>
    request<void>("POST", `/drives/${driveId}/rip`, rip),
  settingUp: (driveId: string, waiting: boolean) =>
    request<void>("PUT", `/drives/${driveId}/setting-up`, { waiting }),
  analyze: (driveId: string) => request<{ number: number }>("POST", `/drives/${driveId}/analysis`),
  cancelAnalysis: (driveId: string) => request<void>("DELETE", `/drives/${driveId}/analysis`),
  eject: (driveId: string) => request<void>("POST", `/drives/${driveId}/eject`),
  lookUp: (driveId: string) => request<Pick<Disc, "lookup">>("POST", `/drives/${driveId}/look-up`),
  listOthers: (driveId: string) => request<void>("POST", `/drives/${driveId}/other-releases`),
  search: (driveId: string, words: SearchWords) =>
    request<{ releases: Found[]; more: boolean }>("POST", `/drives/${driveId}/search`, words),
  saveDetails: (id: number, details: Details) =>
    request<void>("PUT", `/rips/${id}/details`, details),
  moveToLibrary: (id: number) => request<void>("POST", `/rips/${id}/to-library`),
  cancelRip: (id: number) => request<void>("POST", `/rips/${id}/cancel`),
  ripOutput: (id: number) =>
    request<{ lines: string[]; now: string }>("GET", `/rips/${id}/output`),
  clearRip: (id: number) => request<void>("POST", `/rips/${id}/clear`),
  retryRip: (id: number, options: RipOptions) =>
    request<void>("POST", `/rips/${id}/retry`, { options }),
  keepRip: (id: number) => request<void>("POST", `/rips/${id}/keep`),
  deleteRip: (id: number) => request<void>("DELETE", `/rips/${id}`),
  history: (words: string, result: string, limit: number) => {
    const asked = new URLSearchParams({ words, limit: String(limit), ...(result && { result }) });
    return request<History>("GET", `/history?${asked}`);
  },
  historyDetails: (id: number) => request<HistoryDetails>("GET", `/history/${id}`),
  removeFromHistory: (id: number) => request<void>("DELETE", `/history/${id}`),
  clearHistory: () => request<void>("DELETE", "/history"),
  settings: () => request<Settings>("GET", "/settings"),
  folders: () => request<Folders>("GET", "/folders"),
  saveRipping: (ripping: RipSettings) => request<void>("PUT", "/settings/ripping", ripping),
  saveNaming: (naming: Naming) => request<void>("PUT", "/settings/naming", naming),
  previewNames: (naming: Naming) => request<NamesPreview>("POST", "/names/preview", naming),
  saveAlerts: (alerts: AlertSwitches) => request<void>("PUT", "/settings/alerts", alerts),
  saveIntroductions: (hidden: Introduction[]) =>
    request<void>("PUT", "/settings/introductions", { hidden }),
  saveDashboard: (look: DashboardLook) => request<void>("PUT", "/settings/dashboard", look),
  connectAlerts: (address: string) => request<void>("PUT", "/alert-service", { address }),
  disconnectAlerts: () => request<void>("DELETE", "/alert-service"),
  testAlert: () => request<void>("POST", "/alert-service/test"),
  simulate: (serial: string, action: SimulatedAction) =>
    request<void>("POST", `/simulation/${serial}/${action}`),
};
