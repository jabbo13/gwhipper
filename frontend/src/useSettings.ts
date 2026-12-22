import { createContext, useContext, useRef, useState } from "react";
import { api, type Introduction, type Settings } from "./api";
import { errorWords } from "./words";

export interface SettingsStore {
  settings: Settings;
  /** Shows a change at once, saves it, and undoes it if it couldn't be saved. */
  change: (next: Partial<Settings>, save: () => Promise<void>) => Promise<void>;
  /** After something that only the server knows the result of. */
  reload: () => Promise<void>;
}

export const SettingsContext = createContext<SettingsStore | null>(null);

export function useSettings(): SettingsStore {
  const store = useContext(SettingsContext);
  if (!store) throw new Error("Settings are used outside the shell");
  return store;
}

export const isHidden = (settings: Settings, name: Introduction) =>
  settings.hidden_introductions.includes(name);

let queue: Promise<unknown> = Promise.resolve();

/** Sends requests one after another, so that the last choice is the one that stays. */
export function inOrder<T>(request: () => Promise<T>): Promise<T> {
  const result = queue.then(request);
  queue = result.catch(() => undefined);
  return result;
}

let unsaved = 0;

export function saveSettings(save: () => Promise<void>): Promise<void> {
  unsaved += 1;
  return inOrder(save).finally(() => {
    unsaved -= 1;
  });
}

/** An answer from before a newer change would hide that change, so it asks again. */
export async function readSettings(): Promise<Settings> {
  const found = await inOrder(api.settings);
  return unsaved > 0 ? readSettings() : found;
}

/** Says how saving went. "action" starts at once: use inOrder for its requests. */
export function useSaving() {
  const [saved, setSaved] = useState("");
  const [problem, setProblem] = useState("");
  const latest = useRef(0);

  async function save(action: () => Promise<void>, done = "Saved.") {
    const number = ++latest.current;
    setSaved("");
    setProblem("");
    try {
      await action();
      if (number === latest.current) setSaved(done);
    } catch (error) {
      setProblem(errorWords(error));
    }
  }
  return { save, saved, problem };
}
