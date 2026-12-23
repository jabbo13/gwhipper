import { useEffect, useState } from "react";
import { api, type Drive } from "./api";
import { Dialog } from "./Dialog";
import { cacheHelp, errorWords } from "./words";

/** Guides someone through whipper's analysis of a drive, which needs a CD. */
export function AnalyzeDialog({
  drive,
  name,
  onClose,
}: {
  drive: Drive;
  name: string;
  onClose: () => void;
}) {
  const { analysis } = drive;
  /** The analysis that this window is about. */
  const [number, setNumber] = useState(analysis?.state === "running" ? analysis.number : null);
  const [problem, setProblem] = useState("");
  const [early, setEarly] = useState(false);
  const [busy, setBusy] = useState(false);
  const { id } = drive;

  // A CD that goes in now is meant for this, even if automatic ripping is on.
  useEffect(() => {
    const say = (waiting: boolean) => void api.settingUp(id, waiting).catch(() => undefined);
    say(true);
    return () => say(false);
  }, [id]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setEarly(false);
    setProblem("");
    try {
      await action();
    } catch (error) {
      setProblem(errorWords(error));
    }
    setBusy(false);
  }
  const start = () =>
    run(async () => {
      setNumber((await api.analyze(id)).number);
    });

  const ripping = drive.rip?.state === "ripping";
  const ready = drive.state === "disc_ready" && !ripping;
  // The page may hear about a new one a moment later.
  const state = number === null ? "waiting" : analysis?.number === number ? analysis.state : "running";
  const waiting = state !== "running" && state !== "done";

  return (
    <Dialog title={`${state === "running" ? "Analyzing" : "Analyze"} ${name}`} onClose={onClose}>
      <div className="spaced">
        {state !== "done" && (
          <p>
            Many drives keep music they have just read in a small memory, the audio cache. That can
            hide reading errors. {state === "running" ? "whipper is checking" : "whipper checks once"}{" "}
            whether it can get around this drive's cache.
          </p>
        )}
        {waiting && (
          <p>
            Insert <strong>a relatively popular CD that has a good chance of being in the
            AccurateRip database</strong>. The check only reads it.
          </p>
        )}
        <div role="status" className="spaced">
          {(state === "failed" || state === "canceled") && (
            <p>
              <strong>The analysis didn't finish.</strong> Try again, or use another CD. You can still
              rip without it.
            </p>
          )}
          {waiting && <p>{discWords(drive, ripping)}</p>}
          {state === "running" && (
            <p>
              <strong>This can take a few minutes.</strong> Keep the CD in. You can close this window,
              and the analysis goes on. The result will be in the drive's settings.
            </p>
          )}
          {state === "done" && drive.defeats_cache !== null && (
            <p>
              <strong>
                {drive.defeats_cache
                  ? "whipper can defeat this drive's audio cache."
                  : "whipper can't defeat this drive's audio cache."}
              </strong>{" "}
              {cacheHelp(drive.defeats_cache)}
            </p>
          )}
        </div>
        <div role="alert">
          {early && waiting && !ready && (
            <p className="error">
              {ripping ? "Wait until the rip is done." : "Insert an audio CD first."}
            </p>
          )}
          {problem && <p className="error">{problem}</p>}
        </div>
      </div>
      <div className="actions foot">
        {waiting && (
          <>
            {/* Pressing it too early still works: it says what is missing. */}
            <button
              type="button"
              className="primary"
              disabled={busy}
              aria-disabled={!ready}
              onClick={() => (ready ? void start() : setEarly(true))}
            >
              Analyze drive
            </button>
            <button type="button" onClick={onClose}>
              Do this later
            </button>
          </>
        )}
        {state === "running" && (
          <>
            <button type="button" className="primary" onClick={onClose}>
              Close
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(() => api.cancelAnalysis(id))}
            >
              Cancel analysis
            </button>
          </>
        )}
        {state === "done" && (
          <button type="button" className="primary" onClick={onClose}>
            Done
          </button>
        )}
      </div>
    </Dialog>
  );
}

function discWords(drive: Drive, ripping: boolean): string {
  if (ripping) return "This drive is ripping. It can be analyzed once that's done.";
  switch (drive.state) {
    case "disc_ready":
      return "A CD is in. The drive is ready to be analyzed.";
    case "reading":
      return "Reading the disc…";
    case "not_audio":
      return "This isn't an audio CD. Swap it for one.";
    case "not_connected":
      return "The drive isn't connected.";
    default:
      return "Waiting for a CD.";
  }
}
