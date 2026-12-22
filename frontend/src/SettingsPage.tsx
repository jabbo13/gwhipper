import { useId, useRef, useState } from "react";
import { api, type Appearance, type Status } from "./api";
import { Disc } from "./Disc";
import { PageHeading } from "./Field";
import { PasswordDialog } from "./PasswordDialog";
import { errorWords, highlightWords, themeWords } from "./words";

export function SettingsPage({
  status,
  onAppearance,
}: {
  status: Status;
  onAppearance: (appearance: Appearance) => void;
}) {
  const [changingPassword, setChangingPassword] = useState(false);
  const [saved, setSaved] = useState("");
  const [problem, setProblem] = useState("");
  const saving = useRef(Promise.resolve());
  const onServer = useRef(status.appearance);
  const look = status.appearance;

  function choose(change: Partial<Appearance>) {
    const next = { ...look, ...change };
    onAppearance(next);
    setSaved("");
    setProblem("");
    // One at a time, so that the last choice is the one that stays.
    saving.current = saving.current.then(async () => {
      try {
        await api.saveAppearance(next);
        onServer.current = next;
        setSaved("Saved.");
      } catch (error) {
        onAppearance(onServer.current);
        setProblem(errorWords(error));
      }
    });
  }

  return (
    <div className="settings">
      <PageHeading>Settings</PageHeading>
      <section aria-labelledby="appearance">
        <h2 id="appearance">Appearance</h2>
        <p className="quiet">Used on every device that opens this gwhipper.</p>
        <Choices
          title="Theme"
          name="theme"
          words={themeWords}
          value={look.theme}
          onChoose={(theme) => choose({ theme })}
        />
        <Choices
          title="Highlight color"
          hint="Marks drives that need you."
          name="highlight"
          words={highlightWords}
          value={look.highlight}
          onChoose={(highlight) => choose({ highlight })}
          swatches
        />
        <figure>
          <figcaption>Preview</figcaption>
          <div className="card needs-you">
            <Disc state="not_audio" />
            <div className="card-text">
              <p className="name">Example drive</p>
              <p className="main-words">Not an audio CD</p>
              <p>Swap it for an audio CD.</p>
            </div>
          </div>
        </figure>
        <p role="status" className="quiet save-note">
          {saved}
        </p>
        <div role="alert">{problem && <p className="error">{problem}</p>}</div>
      </section>
      {!status.login_disabled && (
        <section aria-labelledby="sign-in">
          <h2 id="sign-in">Sign-in</h2>
          <p className="quiet">Each browser stays signed in for 90 days.</p>
          <button type="button" onClick={() => setChangingPassword(true)}>
            Change password
          </button>
        </section>
      )}
      {changingPassword && (
        <PasswordDialog
          minPassword={status.min_password}
          onClose={() => setChangingPassword(false)}
        />
      )}
    </div>
  );
}

function Choices<T extends string>({
  title,
  hint,
  name,
  words,
  value,
  onChoose,
  swatches,
}: {
  title: string;
  hint?: string;
  name: string;
  words: Record<T, string>;
  value: T;
  onChoose: (value: T) => void;
  swatches?: boolean;
}) {
  const id = useId();
  return (
    <fieldset aria-describedby={hint && id}>
      <legend>{title}</legend>
      {hint && (
        <p className="quiet" id={id}>
          {hint}
        </p>
      )}
      <div className="choices">
        {(Object.entries(words) as [T, string][]).map(([option, label]) => (
          <label key={option}>
            <input
              type="radio"
              name={name}
              checked={option === value}
              onChange={() => onChoose(option)}
            />
            {swatches && <span className="swatch" data-highlight={option} />}
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
