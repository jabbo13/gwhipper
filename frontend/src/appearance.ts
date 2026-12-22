import type { Appearance } from "./api";

const KEY = "gwhipper-appearance";

export function showAppearance({ theme, highlight }: Appearance): void {
  document.documentElement.dataset.theme = theme;
  document.documentElement.dataset.highlight = highlight;
  try {
    localStorage.setItem(KEY, JSON.stringify({ theme, highlight }));
  } catch {
    // Only a shortcut. The server has the real setting.
  }
}

/** Avoids a flash of the wrong theme before the server has answered. */
export function showRememberedAppearance(): void {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "null");
    if (saved) showAppearance(saved);
  } catch {
    // Nothing usable was remembered.
  }
}
