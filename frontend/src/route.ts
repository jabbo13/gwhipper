import { useSyncExternalStore } from "react";

export type Route = "drives" | "settings";

function listen(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}

/** Which page the address asks for, so that the Back button and bookmarks work. */
export function useRoute(): Route {
  return useSyncExternalStore(listen, () =>
    window.location.hash === "#/settings" ? "settings" : "drives",
  );
}
