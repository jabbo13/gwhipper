import { createContext, useContext, useRef, useState } from "react";
import type { Introduction, Settings } from "./api";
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

/** Saves choices one at a time, and says how that went. */
export function useSaving() {
  const [saved, setSaved] = useState("");
  const [problem, setProblem] = useState("");
  const queue = useRef(Promise.resolve());

  function save(action: () => Promise<void>, done = "Saved.") {
    setSaved("");
    setProblem("");
    queue.current = queue.current.then(async () => {
      try {
        await action();
        setSaved(done);
      } catch (error) {
        setProblem(errorWords(error));
      }
    });
    return queue.current;
  }
  return { save, saved, problem };
}
