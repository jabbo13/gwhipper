import { type FormEvent, useId, useState } from "react";
import { api, type Drive, type DriveType } from "./api";
import { Dialog } from "./Dialog";
import { Field, useFocusOnError } from "./Field";
import {
  cacheWords,
  errorWords,
  makerOnAccurateRip,
  modelName,
  offsetListUrl,
  showOffset,
  stateHelp,
  typeWords,
} from "./words";

const LIMIT = 5000;

/** Accepts "+6", "6" and "-102". Nothing typed means not set. */
export function parseOffset(text: string): number | null | undefined {
  const plain = text.trim().replace("−", "-");
  if (!plain) return null;
  if (!/^[+-]?\d{1,4}$/.test(plain)) return undefined;
  const value = Number(plain);
  return Math.abs(value) <= LIMIT ? value : undefined;
}

/** What gwhipper knows about the hardware. */
export function DriveDetails({ drive, inCard }: { drive: Drive; inCard?: boolean }) {
  const details = [
    ["Model", modelName(drive)],
    ["Serial number", drive.serial ?? "None reported"],
    ["Device", drive.device ?? "Not connected"],
  ];
  if (inCard) {
    if (!drive.name) details.shift(); // The card is already titled with the model.
    const offset = drive.read_offset;
    details.push(["Read offset", offset === null ? "Not set" : showOffset(offset)]);
  }
  if (!drive.needs_setup) details.push(["Audio cache", cacheWords(drive.defeats_cache)]);
  return (
    <dl>
      {details.map(([term, value]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function DriveDialog({
  drive,
  name: shownName,
  onAnalyze,
  onClose,
}: {
  drive: Drive;
  name: string;
  /** Goes on to the analysis of its audio cache. */
  onAnalyze: () => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(drive.name);
  const [location, setLocation] = useState(drive.location);
  const [type, setType] = useState<DriveType | "">(drive.type ?? "");
  const [offset, setOffset] = useState(
    drive.read_offset === null ? "" : showOffset(drive.read_offset),
  );
  const [offsetError, setOffsetError] = useState<{ text: string } | null>(null);
  const [problem, setProblem] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const form = useFocusOnError(offsetError);
  const typeId = useId();

  async function run(action: () => Promise<unknown>, next = onClose) {
    setBusy(true);
    setProblem("");
    try {
      await action();
      next();
    } catch (error) {
      setProblem(errorWords(error));
      setBusy(false);
    }
  }

  const usable = drive.state !== "not_connected" && drive.state !== "cant_open";
  const isNew = drive.needs_setup && usable;

  async function save(analyze: boolean) {
    const readOffset = parseOffset(offset);
    if (readOffset === undefined) {
      setOffsetError({ text: "Enter a whole number with its plus or minus sign, such as +6 or -102." });
      return;
    }
    setOffsetError(null);
    await run(
      () => api.saveDrive(drive.id, { name, location, type: type || null, read_offset: readOffset }),
      analyze && readOffset !== null ? onAnalyze : onClose,
    );
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(isNew);
  }

  const maker = makerOnAccurateRip(drive);
  return (
    <Dialog title={drive.needs_setup ? `Set up ${shownName}` : `Settings for ${shownName}`} onClose={onClose}>
      {stateHelp[drive.state] && <p>{stateHelp[drive.state]}</p>}
      <DriveDetails drive={drive} />
      <form ref={form} onSubmit={submit} noValidate>
        <Field
          label="Read offset"
          hint={
            <>
              Find your drive{maker && <>, listed under <strong>{maker}</strong>,</>} on{" "}
              <a href={offsetListUrl} target="_blank" rel="noreferrer">
                AccurateRip's list (opens in a new tab)
              </a>
              . Include the plus or minus sign, such as +6 or -102.
            </>
          }
          more={
            <>
              <p>
                <strong>What is a read offset?</strong> A small timing correction that accurate rips
                need. Every drive of the same model uses the same number.
              </p>
              <p>
                Search the list for <strong>{drive.model.trim() || modelName(drive)}</strong>, and enter
                the number exactly as it is shown there. A number without a sign counts as plus.
              </p>
            </>
          }
          error={offsetError?.text}
          value={offset}
          onChange={(e) => setOffset(e.target.value)}
          autoComplete="off"
          maxLength={6}
        />
        <Field
          label="Name (optional)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={60}
          autoComplete="off"
        />
        <Field
          label="Location (optional)"
          hint="Where it is on the machine, such as “top left”."
          value={location}
          onChange={(e) => setLocation(e.target.value)}
          maxLength={100}
          autoComplete="off"
        />
        <div className="field">
          <label htmlFor={typeId}>Type (optional)</label>
          <select
            id={typeId}
            value={type}
            onChange={(e) => setType(e.target.value as DriveType | "")}
          >
            <option value="">Not chosen</option>
            {Object.entries(typeWords).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div role="alert">{problem && <p className="error">{problem}</p>}</div>
        <div className="actions">
          <button type="submit" className="primary" disabled={busy}>
            {isNew ? "Save and continue" : "Save"}
          </button>
          {!drive.needs_setup && usable && (
            <button type="button" disabled={busy} onClick={() => void save(true)}>
              Save and analyze drive
            </button>
          )}
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          {drive.saved && !confirming && (
            <button type="button" onClick={() => setConfirming(true)}>
              Remove drive…
            </button>
          )}
        </div>
        {confirming && (
          <div className="confirm" role="alert">
            <p>
              Remove this drive and forget its settings? If it's still connected, it will be listed
              again as a new drive.
            </p>
            <div className="actions">
              <button
                type="button"
                disabled={busy}
                onClick={() => run(() => api.removeDrive(drive.id))}
              >
                Remove drive
              </button>
              <button type="button" onClick={() => setConfirming(false)}>
                Keep drive
              </button>
            </div>
          </div>
        )}
      </form>
    </Dialog>
  );
}
