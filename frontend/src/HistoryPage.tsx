import { useEffect, useRef, useState } from "react";
import { api, type History, type HistoryDetails, type HistoryRip, type RipState } from "./api";
import { Album, Cover } from "./Cover";
import { Dialog } from "./Dialog";
import { PageHeading } from "./Field";
import { Icon, type IconName } from "./Icon";
import { ConfirmDialog, Tracks } from "./RipDialogs";
import { useKeptFocus } from "./useKeptFocus";
import {
  chosenWords,
  dateWords,
  errorWords,
  minutesWords,
  momentWords,
  resultHelp,
  resultWords,
} from "./words";

const AT_ONCE = 50;
const icons: Record<RipState, IconName> = {
  ripping: "ripping",
  finished: "done",
  kept: "done",
  pending: "pending",
  failed: "failed",
  interrupted: "warning",
  deleted: "failed",
  canceled: "failed",
};
const results = Object.entries(resultWords) as [keyof typeof resultWords, string][];
const nameOf = (state: RipState) => (state === "ripping" ? "" : resultWords[state]);

type Open = { action: "details" | "remove"; rip: HistoryRip } | { action: "clear" };

/** Every rip that has ended. `news` changes when there may be another. */
export function HistoryPage({ news }: { news: string }) {
  const [words, setWords] = useState("");
  const [result, setResult] = useState("");
  const [limit, setLimit] = useState(AT_ONCE);
  const [reloads, setReloads] = useState(0);
  const [found, setFound] = useState<History | null>(null);
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState("");
  const [open, setOpen] = useState<Open | null>(null);
  const page = useKeptFocus<HTMLDivElement>("h1");
  const list = useRef<HTMLUListElement>(null);
  const search = useRef<HTMLInputElement>(null);
  /** The first of the rips that "Show more" adds. */
  const next = useRef<number | null>(null);
  const close = () => setOpen(null);
  const asking = words.trim() !== "" || result !== "";

  useEffect(() => {
    let current = true;
    // Someone may still be typing.
    const wait = setTimeout(async () => {
      try {
        const answer = await api.history(words, result, limit);
        if (!current) return;
        setFound(answer);
        setProblem("");
      } catch (error) {
        if (current) setProblem(errorWords(error));
      }
    }, 200);
    return () => {
      current = false;
      clearTimeout(wait);
    };
    // oxlint-disable-next-line react/exhaustive-effect-dependencies -- the last two only say when to ask again
  }, [words, result, limit, news, reloads]);

  useEffect(() => {
    if (next.current === null || !found) return;
    const row = list.current?.children[next.current];
    if (!row) return;
    next.current = null;
    row.querySelector("button")?.focus();
  }, [found]);

  function look(change: () => void) {
    change();
    setLimit(AT_ONCE);
    setDone("");
  }
  function removed(what: string) {
    setDone(what);
    setReloads((count) => count + 1);
  }

  return (
    <div ref={page}>
      <div className="history-top">
        <PageHeading>History</PageHeading>
        {found && found.removable > 0 && (
          <button type="button" className="link" onClick={() => setOpen({ action: "clear" })}>
            Clear history
          </button>
        )}
      </div>
      <p>Every rip that has ended. Removing one never touches your music.</p>
      <div className="history-find" role="search">
        <div className="field">
          <label htmlFor="words">Search by album or artist</label>
          <input
            ref={search}
            id="words"
            type="text"
            autoComplete="off"
            maxLength={300}
            value={words}
            onChange={(event) => look(() => setWords(event.target.value))}
          />
        </div>
        <div className="field">
          <label htmlFor="result">Result</label>
          <select
            id="result"
            value={result}
            onChange={(event) => look(() => setResult(event.target.value))}
          >
            <option value="">All results</option>
            {results.map(([state, name]) => (
              <option key={state} value={state}>
                {name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div role="alert">{problem && <p className="error">{problem}</p>}</div>
      <div role="status">
        {done && <p className="news">{done}</p>}
        {found && <p className="quiet">{countWords(found.matching, asking)}</p>}
      </div>
      {found?.matching === 0 && asking && (
        <button
          type="button"
          onClick={() => {
            look(() => {
              setWords("");
              setResult("");
            });
            search.current?.focus();
          }}
        >
          Clear search
        </button>
      )}
      {found && found.rips.length > 0 && (
        <ul className="history" ref={list}>
          {found.rips.map((rip) => (
            <Row key={rip.id} rip={rip} onOpen={() => setOpen({ action: "details", rip })} />
          ))}
        </ul>
      )}
      {found && found.rips.length < found.matching && (
        <button
          type="button"
          onClick={() => {
            next.current = found.rips.length;
            setLimit(found.rips.length + AT_ONCE);
          }}
        >
          Show more
        </button>
      )}
      {open?.action === "details" && (
        <DetailsDialog
          rip={open.rip}
          onRemove={() => setOpen({ action: "remove", rip: open.rip })}
          onClose={close}
        />
      )}
      {open?.action === "remove" && (
        <ConfirmDialog
          title={`Remove ${open.rip.title} from the history?`}
          action="Remove from history"
          keep="Don't remove"
          onConfirm={async () => {
            await api.removeFromHistory(open.rip.id);
            removed(`${open.rip.title} was removed from the history.`);
          }}
          onClose={close}
        >
          <div className="confirm-more">
            <p>
              <strong>Your music stays.</strong> This removes the record of this rip and its log. It
              can't be undone.
            </p>
            <p>
              gwhipper may then no longer warn you that you already have this album, if you renamed
              its folder.
            </p>
          </div>
        </ConfirmDialog>
      )}
      {open?.action === "clear" && found && (
        <ConfirmDialog
          title="Clear the whole history?"
          action="Clear history"
          keep="Don't clear"
          onConfirm={async () => {
            await api.clearHistory();
            removed("The history was cleared.");
          }}
          onClose={close}
        >
          <div className="confirm-more">
            <p>
              <strong>Your music stays.</strong> This removes the records of{" "}
              {ripCount(found.removable)} and their logs
              {asking && ", not only those that match your search"}. It can't be undone.
            </p>
            <p>
              gwhipper may then no longer warn you about an album that you already have, if you
              renamed its folder.
            </p>
            {found.waiting > 0 && (
              <p>
                {ripCount(found.waiting)} {found.waiting === 1 ? "stays" : "stay"}, because{" "}
                {found.waiting === 1 ? "it still waits" : "they still wait"} under Failed rips or
                Pending.
              </p>
            )}
          </div>
        </ConfirmDialog>
      )}
    </div>
  );
}

const ripCount = (count: number) => `${count} ${count === 1 ? "rip" : "rips"}`;

function countWords(count: number, asking: boolean): string {
  if (!asking) return count ? ripCount(count) : "None yet. Rips are listed here once they end.";
  if (!count) return "No rips match";
  return `${ripCount(count)} ${count === 1 ? "matches" : "match"}`;
}

function Row({ rip, onOpen }: { rip: HistoryRip; onOpen: () => void }) {
  const [page, name] = rip.state === "pending" ? ["pending", "Pending"] : ["failed", "Failed rips"];
  return (
    <li>
      <div className="sleeve">
        <Icon name="drives" />
        <Cover releaseId={rip.release_id} />
      </div>
      <div>
        <h2>{rip.title}</h2>
        {rip.artist && <p className="quiet">{rip.artist}</p>}
      </div>
      <div className="when">
        {rip.ended_at !== null && <p>{momentWords(rip.ended_at)}</p>}
        <p className="quiet">{rip.drive_name}</p>
      </div>
      <div className="outcome">
        <strong>
          <Icon name={icons[rip.state]} />
          {nameOf(rip.state)}
        </strong>
        <p>{resultHelp(rip)}</p>
        {rip.waiting && (
          <a href={`#/${page}`}>
            See it in {name}
            <span className="visually-hidden"> ({rip.title})</span>
          </a>
        )}
      </div>
      <button type="button" onClick={onOpen}>
        Details<span className="visually-hidden"> ({rip.title})</span>
      </button>
    </li>
  );
}

function DetailsDialog({
  rip,
  onRemove,
  onClose,
}: {
  rip: HistoryRip;
  onRemove: () => void;
  onClose: () => void;
}) {
  const [details, setDetails] = useState<HistoryDetails | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    let current = true;
    api.historyDetails(rip.id).then(
      (answer) => current && setDetails(answer),
      (error) => current && setProblem(errorWords(error)),
    );
    return () => {
      current = false;
    };
  }, [rip.id]);

  const facts = details ? factsOf(details) : [];
  return (
    <Dialog title={`Rip of ${rip.title}`} wide onClose={onClose}>
      <Album releaseId={rip.release_id} title={rip.title} artist={rip.artist}>
        {`${nameOf(rip.state)}. ${resultHelp(rip)}.`}
      </Album>
      <div role="alert">{problem && <p className="error">{problem}</p>}</div>
      {details && (
        <>
          <dl className="rip-facts">
            {facts.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <Tracks rip={details.rip} hasTracks={details.has_tracks} />
          <Log details={details} />
        </>
      )}
      <div className="actions foot">
        <button type="button" className="primary" onClick={onClose}>
          Close
        </button>
        {!rip.waiting && (
          <button type="button" onClick={onRemove}>
            Remove from history
          </button>
        )}
      </div>
    </Dialog>
  );
}

function factsOf({ rip, minutes, folder, has_tracks, no_cover }: HistoryDetails) {
  const facts: [string, string][] = [];
  if (rip.ended_at !== null) {
    const took = minutes === null ? "" : `. It took ${minutesWords(minutes)}.`;
    const ripped = ["finished", "pending", "kept"].includes(rip.state);
    facts.push([ripped ? "Ripped" : "Ended", dateWords(rip.ended_at) + took]);
  }
  facts.push(["Drive", rip.drive_name]);
  if (folder) facts.push(["Folder", folder]);
  if (rip.chosen_by) facts.push(["Release", chosenWords(rip).replace(/^Release c/, "C")]);
  const notes = [];
  if (folder && !has_tracks) notes.push("The files are no longer in this folder.");
  if (no_cover) notes.push("No cover art was found.");
  if (notes.length) facts.push(["Notes", notes.join(" ")]);
  return facts;
}

/** whipper's log, or what it said if there is none. */
function Log({ details }: { details: HistoryDetails }) {
  const text = useRef<HTMLPreElement>(null);
  const [said, setSaid] = useState("");
  const name = details.log === null ? "What whipper said" : "whipper's log";
  const content = details.log ?? details.rip.messages.join("\n");
  if (!content) return <p className="quiet after-about">There is no log of this rip.</p>;

  async function copy() {
    setSaid("");
    const copied = await copyText(content, text.current);
    setSaid(copied ? "Copied." : "The browser didn't allow that. Select the text to copy it.");
  }
  return (
    <details className="log">
      <summary>{name}</summary>
      {/* oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- it scrolls, so the keyboard must reach it */}
      <pre ref={text} tabIndex={0} role="region" aria-label={name}>
        {content}
      </pre>
      <div className="actions">
        <button type="button" onClick={copy}>
          {details.log === null ? "Copy" : "Copy the log"}
        </button>
        <span role="status">{said}</span>
      </div>
    </details>
  );
}

async function copyText(content: string, shown: HTMLElement | null): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(content);
    return true;
  } catch {
    // Browsers only offer that on https addresses, and many people have none at home.
    const selection = getSelection();
    if (!shown || !selection) return false;
    selection.selectAllChildren(shown);
    const copied = document.execCommand("copy");
    if (copied) selection.removeAllRanges();
    return copied;
  }
}
