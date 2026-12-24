import { useState } from "react";
import { api, type Drive, type Rip } from "./api";
import { Cover } from "./Cover";
import { PageHeading } from "./Field";
import { DeleteDialog, ProblemDialog, RetryDialog, retryWords, TracksDialog } from "./RipDialogs";
import { useKeptFocus } from "./useKeptFocus";
import { errorWords, nameAmong, reasonWords } from "./words";

const DONE = new Set(["ripped", "accurate", "no_match", "not_in_database"]);

/** Everything that failed or was interrupted and still needs a decision. */
export function FailedRips({ rips, drives }: { rips: Rip[] | null; drives: Drive[] | null }) {
  const [open, setOpen] = useState<{ action: "retry" | "delete" | "tracks"; rip: Rip } | null>(null);
  const [problem, setProblem] = useState("");
  const close = () => setOpen(null);
  const page = useKeptFocus<HTMLDivElement>("h1");

  async function keep(rip: Rip) {
    try {
      await api.keepRip(rip.id);
    } catch (error) {
      setProblem(errorWords(error));
    }
  }

  return (
    <div className="failed-rips" ref={page}>
      <PageHeading>Failed rips</PageHeading>
      {rips?.length === 0 ? (
        <p>None right now. Rips that fail or are interrupted are listed here.</p>
      ) : (
        <p>
          Rips that failed or were interrupted. They stay here until you decide, or until a new rip
          of the same CD succeeds.
        </p>
      )}
      {rips && rips.length > 0 && (
        <ul className="set-aside">
          {rips.map((rip) => (
            <li key={rip.id}>
              <div className="sleeve">
                <Cover releaseId={rip.release_id} group={rip.release_group} />
              </div>
              <div>
                <h2>{rip.title}</h2>
                {rip.artist && <p className="quiet">{rip.artist}</p>}
                <p className="why">
                  {rip.state === "interrupted" ? "Rip interrupted" : "Rip failed"}: {afterColon(reasonWords(rip))}
                </p>
                <p>{leftWords(rip, drives ?? [])}</p>
                <button
                  type="button"
                  className="link"
                  onClick={() => setOpen({ action: "tracks", rip })}
                >
                  Show tracks<span className="visually-hidden"> ({rip.title})</span>
                </button>
                {rip.reason === "whipper" && rip.messages.length > 0 && (
                  <details>
                    <summary>What whipper said</summary>
                    {/* oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- it scrolls, so the keyboard must reach it */}
                    <pre tabIndex={0} role="region" aria-label={`Messages about ${rip.title}`}>
                      {rip.messages.join("\n")}
                    </pre>
                  </details>
                )}
              </div>
              <div className="actions">
                {rip.disc_in && (
                  <button
                    type="button"
                    className="primary"
                    onClick={() => setOpen({ action: "retry", rip })}
                  >
                    {retryWords(rip)}
                    <span className="visually-hidden"> ({rip.title})</span>
                  </button>
                )}
                {rip.has_files && (
                  <button type="button" onClick={() => keep(rip)}>
                    Keep it anyway<span className="visually-hidden"> ({rip.title})</span>
                  </button>
                )}
                <button type="button" onClick={() => setOpen({ action: "delete", rip })}>
                  Delete<span className="visually-hidden"> ({rip.title})</span>
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {open?.action === "retry" && <RetryDialog rip={open.rip} onClose={close} />}
      {open?.action === "tracks" && (
        <TracksDialog rip={open.rip} name={open.rip.drive_name} onClose={close} />
      )}
      {open?.action === "delete" && <DeleteDialog rip={open.rip} onClose={close} />}
      {problem && <ProblemDialog text={problem} onClose={() => setProblem("")} />}
    </div>
  );
}

const afterColon = (words: string) => words.charAt(0).toLowerCase() + words.slice(1);

/** What there is of a rip, and where its disc is. */
function leftWords(rip: Rip, drives: Drive[]): string {
  const done = rip.tracks.filter((track) => DONE.has(track.state)).length;
  const drive = drives.find((d) => d.id === rip.disc_in);
  const where = drive
    ? `The disc is in ${nameAmong(drive, drives)}.`
    : `To ${rip.state === "interrupted" ? "start again" : "retry"}, put the CD back in any drive.`;
  return `${done} of ${rip.tracks.length} tracks ripped in ${rip.drive_name}. ${where}`;
}
