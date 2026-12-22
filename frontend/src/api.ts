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
}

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

export type SimulatedAction = "insert" | "insert-data" | "open" | "close" | "unplug" | "plug";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly reason: string,
    readonly seconds: number | null = null,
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
    throw new ApiError(reply.status, reason, details.seconds ?? null);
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
  simulate: (serial: string, action: SimulatedAction) =>
    request<void>("POST", `/simulation/${serial}/${action}`),
};
