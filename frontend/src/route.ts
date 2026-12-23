import { useSyncExternalStore } from "react";

export const settingsPages = [
  "ripping",
  "files",
  "alerts",
  "dashboard",
  "appearance",
  "sign-in",
] as const;
export type SettingsPageName = (typeof settingsPages)[number];
export type Route = { page: "drives" } | { page: "failed" | "pending" | "history" } | {
  page: "settings";
  section: SettingsPageName;
};

function listen(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}

function read(address: string): Route {
  const [page, section] = address.replace(/^#\//, "").split("/");
  if (page === "failed" || page === "pending" || page === "history") return { page };
  if (page !== "settings") return { page: "drives" };
  return { page, section: settingsPages.find((name) => name === section) ?? "ripping" };
}

/** Which page the address asks for, so that the Back button and bookmarks work. */
export function useRoute(): Route {
  return read(useSyncExternalStore(listen, () => window.location.hash));
}
