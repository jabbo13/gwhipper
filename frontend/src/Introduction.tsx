import { type ReactNode, useState } from "react";
import { api, type Introduction as Name } from "./api";
import { Switch } from "./Choices";
import { isHidden, useSettings } from "./useSettings";

/** A short explanation for people new to ripping. It can be hidden for good. */
export function Introduction({ name, children }: { name: Name; children: ReactNode }) {
  const { settings, change } = useSettings();
  // It stays until the dialog closes, so that a wrong click can be undone.
  const [shown] = useState(() => !isHidden(settings, name));
  if (!shown) return null;

  function hide(on: boolean) {
    const others = settings.hidden_introductions.filter((other) => other !== name);
    const hidden_introductions = on ? [...others, name] : others;
    // If this can't be saved, the box clears itself. Nothing else is lost.
    change({ hidden_introductions }, () => api.saveIntroductions(hidden_introductions)).catch(
      () => undefined,
    );
  }

  return (
    <div className="introduction">
      {children}
      <Switch label="Don't show this again" on={isHidden(settings, name)} onChange={hide} />
    </div>
  );
}
