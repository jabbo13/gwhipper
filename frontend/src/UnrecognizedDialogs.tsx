/** For CDs that MusicBrainz doesn't recognize. */

import { type FormEvent, type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import {
  api,
  type Details,
  type Disc,
  type Found,
  type Release,
  type Rip,
  type SearchWords,
} from "./api";
import { Switch } from "./Choices";
import { Dialog } from "./Dialog";
import { Field, useFocusOnError } from "./Field";
import { Icon } from "./Icon";
import { Fact, HaveNotice, ReleaseChoice, useAction } from "./RipDialogs";
import { readList } from "./titles";
import { errorWords, foundWords } from "./words";

/** What someone searched for and chose, for coming back from another window. */
export interface Search {
  words: SearchWords;
  results: { releases: Found[]; more: boolean } | null;
  chosen: Found | null;
}

const emptySearch: Search = {
  words: { barcode: "", artist: "", album: "" },
  results: null,
  chosen: null,
};

const same = (a: Release, b: Release | null) => a.id === b?.id && a.disc_number === b.disc_number;

export function FindDialog({
  driveId,
  disc,
  name,
  start = emptySearch,
  changedOptions,
  onRip,
  onOptions,
  onDetails,
  onAdd,
  onBack,
  onClose,
}: {
  driveId: string;
  disc: Disc;
  name: string;
  start?: Search | undefined;
  changedOptions: boolean;
  onRip: (release: Found, anyway: boolean) => Promise<void>;
  onOptions: (search: Search) => void;
  onDetails: (search: Search) => void;
  onAdd: (search: Search) => void;
  /** Returns to the releases that match, if it was opened from there. */
  onBack?: ((search: Search) => void) | undefined;
  onClose: () => void;
}) {
  const [search, setSearch] = useState(start);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<{ search?: string; choice?: string }>({});
  const { run, busy, notice, found, setFound } = useAction(onClose);
  const parts = useFocusOnError<HTMLDivElement>(error);
  const id = useId();
  const { words, results, chosen } = search;

  const box = (field: keyof SearchWords) => ({
    value: words[field],
    maxLength: 300,
    autoComplete: "off",
    onChange: (event: { target: { value: string } }) =>
      setSearch({ ...search, words: { ...words, [field]: event.target.value } }),
  });

  async function look(event: FormEvent) {
    event.preventDefault();
    if (searching) return;
    if (!Object.values(words).some((text) => text.trim())) {
      setError({ search: "Enter the barcode, or the artist or album." });
      return;
    }
    setError({});
    setFound(undefined);
    setSearching(true);
    try {
      const next = await api.search(driveId, words);
      // Something may have been typed while it searched.
      setSearch((now) => ({ ...now, results: next, chosen: null }));
    } catch (problem) {
      setError({ search: errorWords(problem) });
    } finally {
      setSearching(false);
    }
  }

  function withChoice(action: (release: Found) => void) {
    if (chosen) action(chosen);
    else setError({ choice: "Choose a release first." });
  }

  const count = results?.releases.length ?? 0;
  const heading = results && foundWords(count, results.more);
  return (
    <Dialog title={`Find the release in ${name}`} onClose={onClose}>
      <p>
        {disc.releases.length > 0
          ? "MusicBrainz may have your release without knowing that this disc belongs to it."
          : "MusicBrainz doesn't know this disc, but it may still have the album."}
      </p>
      <div ref={parts}>
        <form onSubmit={look} noValidate role="search">
          <Field
            label="Barcode"
            hint="The number below the bars on the back of the case. The surest way."
            inputMode="numeric"
            error={error.search}
            {...box("barcode")}
          />
          <p>
            <strong>Or</strong>
          </p>
          <div className="side-by-side">
            <Field label="Artist" {...box("artist")} />
            <Field label="Album" {...box("album")} />
          </div>
          <div className="actions">
            <button type="submit" aria-disabled={searching}>
              {searching ? "Searching…" : "Search"}
            </button>
          </div>
        </form>
        <div role="status" className="visually-hidden">
          {searching ? "Searching" : heading}
        </div>
        {results && count === 0 && (
          <div className="nothing-found">
            <h3>{heading}</h3>
            <p>Check the spelling, or search with fewer words.</p>
          </div>
        )}
        {count > 0 && (
          <fieldset role="radiogroup" aria-invalid={error.choice ? true : undefined}>
            <legend>{heading}</legend>
            {results?.more && <p className="quiet">Add more words to find others.</p>}
            <ul className="releases">
              {results?.releases.map((release) => (
                <ReleaseChoice
                  key={`${release.id} ${release.disc_number}`}
                  group={id}
                  release={release}
                  checked={same(release, chosen)}
                  disabled={!release.fits}
                  onChoose={() => {
                    setSearch({ ...search, chosen: release });
                    setFound(undefined);
                    setError({});
                  }}
                >
                  {release.format && <Fact name="Format" value={release.format} />}
                  <Fact
                    name="Tracks"
                    value={
                      release.fits
                        ? `${release.track_count}, like your CD`
                        : `${release.track_count}. Your CD has ${disc.track_count}, so this isn't it`
                    }
                  />
                </ReleaseChoice>
              ))}
            </ul>
          </fieldset>
        )}
      </div>
      {error.choice && (
        <p className="error" role="alert">
          <Icon name="warning" />
          <span>{error.choice}</span>
        </p>
      )}
      <OtherWays
        title="Not listed?"
        onDetails={() => onDetails(search)}
        onAdd={() => onAdd(search)}
      />
      <div role="status">
        <HaveNotice folder={found} />
      </div>
      {changedOptions && <p>The rip options you changed are kept for this rip.</p>}
      {notice}
      <div className="actions foot">
        {count > 0 && (
          <>
            <button
              type="button"
              className="primary"
              disabled={busy}
              aria-disabled={!chosen}
              onClick={() => withChoice((release) => run(() => onRip(release, Boolean(found))))}
            >
              {!chosen ? "Choose a release first" : found ? "Rip anyway" : "Rip this release"}
            </button>
            <button
              type="button"
              aria-disabled={!chosen}
              onClick={() => withChoice(() => onOptions(search))}
            >
              Rip options
            </button>
          </>
        )}
        {onBack && (
          <button type="button" onClick={() => onBack(search)}>
            Back to releases
          </button>
        )}
        <button type="button" onClick={onClose}>
          Cancel
        </button>
      </div>
    </Dialog>
  );
}

/** What to do when no release is the right one. */
export function OtherWays({
  title,
  onFind,
  onDetails,
  onAdd,
}: {
  title: string;
  onFind?: () => void;
  onDetails: () => void;
  onAdd: () => void;
}) {
  return (
    <section className="other-ways">
      <h3>{title}</h3>
      <div className="actions">
        {onFind && (
          <button type="button" onClick={onFind}>
            Find release
          </button>
        )}
        <button type="button" onClick={onDetails}>
          Enter details myself
        </button>
        <button type="button" onClick={onAdd}>
          Add to MusicBrainz
        </button>
      </div>
    </section>
  );
}

export function AddDialog({
  driveId,
  address,
  onBack,
  onClose,
}: {
  driveId: string;
  address: string;
  onBack: () => void;
  onClose: () => void;
}) {
  const [result, setResult] = useState("");
  const [checking, setChecking] = useState(false);

  async function lookAgain() {
    if (checking) return;
    setChecking(true);
    setResult("");
    try {
      const { lookup } = await api.lookUp(driveId);
      if (lookup === "found") return onClose();
      setResult(
        lookup === "none"
          ? "MusicBrainz still doesn't know this disc. If you just added it, wait a moment, then check again."
          : "Can't reach MusicBrainz. Try again in a moment.",
      );
    } catch (error) {
      setResult(errorWords(error));
    }
    setChecking(false);
  }

  return (
    <Dialog title="Add this CD to MusicBrainz" onClose={onClose}>
      <p>
        Optional. Afterwards, everyone who inserts this CD gets its names, including you. It needs a
        free MusicBrainz account.
      </p>
      <ol className="steps">
        <li>
          <strong>Open MusicBrainz.</strong> The page already has this CD's disc ID.
        </li>
        <li>
          <strong>Find your release there</strong> and add the disc ID to it. If it isn't listed,
          choose to add a new release.
        </li>
        <li>
          <strong>Come back here</strong> and select “Check again”.
        </li>
      </ol>
      <p className="quiet">Only for CDs from a factory, not for ones made at home.</p>
      <div role="status">{result && <p className="result">{result}</p>}</div>
      <div className="actions foot">
        <a className="button primary" href={address} target="_blank" rel="noreferrer">
          Open MusicBrainz (new tab)
        </a>
        <button type="button" aria-disabled={checking} onClick={lookAgain}>
          {checking ? "Checking…" : "Check again"}
        </button>
        <button type="button" onClick={onBack}>
          Back
        </button>
        <button type="button" onClick={onClose}>
          Cancel
        </button>
      </div>
    </Dialog>
  );
}

/** What is typed, which may not be numbers yet. */
export type DetailsDraft = Omit<Details, "disc_number" | "disc_total"> & {
  disc_number: string;
  disc_total: string;
};

type Problems = Partial<Record<"album" | "artist" | "year" | "disc" | "list", string>>;

const nothing: Details = {
  album: "",
  artist: "",
  year: "",
  disc_number: 1,
  disc_total: 1,
  various: false,
  tracks: [],
};

function draftOf(details: Details | null, count: number): DetailsDraft {
  const known = details ?? nothing;
  return {
    ...known,
    disc_number: String(known.disc_number),
    disc_total: String(known.disc_total),
    tracks: Array.from(
      { length: count },
      (_, n) => known.tracks[n] ?? { title: "", artist: "" },
    ),
  };
}

/** What was typed as details, and what is wrong with it. */
export function check(draft: DetailsDraft): { details: Details; problems: Problems } {
  const problems: Problems = {};
  if (!draft.album.trim()) problems.album = "Enter the name of the album.";
  if (!draft.various && !draft.artist.trim()) problems.artist = "Enter the artist.";
  if (!/^(\d{4})?$/.test(draft.year.trim())) {
    problems.year = "Use four digits, or leave it empty.";
  }
  // Empty means that nobody needed it.
  const number = Number(draft.disc_number.trim() || 1);
  const total = Number(draft.disc_total.trim() || 1);
  const usable = (n: number) => Number.isInteger(n) && n >= 1 && n <= 99;
  if (!usable(number) || !usable(total)) problems.disc = "Use numbers from 1 to 99.";
  else if (number > total) problems.disc = `Disc ${number} of ${total} isn't possible.`;
  const details = {
    ...draft,
    year: draft.year.trim(),
    artist: draft.various ? "" : draft.artist,
    disc_number: number,
    disc_total: total,
  };
  return { details, problems };
}

/** Album, artist and tracks, typed by hand: for a new rip, or for one that lacks names. */
export function DetailsDialog({
  title,
  count,
  start,
  rip,
  changedOptions = false,
  onSave,
  onOptions,
  back = "Back to releases",
  onBack,
  onClose,
}: {
  title: string;
  count: number;
  start?: DetailsDraft | undefined;
  /** The rip that these are for, if there already is one. */
  rip?: Rip | undefined;
  changedOptions?: boolean;
  /** `anyway` means that someone saw that the library may have the album. */
  onSave: (details: Details, anyway: boolean) => Promise<void>;
  onOptions?: (draft: DetailsDraft) => void;
  back?: string | undefined;
  /** Returns to the window that it was opened from. What was typed is kept. */
  onBack?: ((draft: DetailsDraft) => void) | undefined;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState(() => start ?? draftOf(rip?.details ?? null, count));
  const [problems, setProblems] = useState<Problems>({});
  const { run, busy, notice, found, setFound } = useAction(onClose);
  const form = useFocusOnError(problems);
  const tracks = useRef<HTMLOListElement>(null);
  const [adding] = useState(() => Boolean(rip?.details));
  const id = useId();

  useEffect(() => {
    // Someone who adds titles has already typed the album.
    if (!adding) return;
    const boxes = [...(tracks.current?.querySelectorAll("input") ?? [])];
    (boxes.find((box) => !box.value) ?? boxes[0])?.focus();
  }, [adding]);

  function change(next: Partial<DetailsDraft>) {
    setDraft((now) => ({ ...now, ...next }));
    if (!("tracks" in next)) setFound(undefined);
  }
  const changeTrack = (n: number, next: Partial<Details["tracks"][number]>) =>
    change({ tracks: draft.tracks.map((track, m) => (m === n ? { ...track, ...next } : track)) });

  function withDetails(action: (details: Details) => void) {
    const { details, problems: now } = check(draft);
    setProblems(now);
    if (Object.keys(now).length === 0) action(details);
  }

  /** Enter goes to the next box, so that nobody starts a rip halfway through the titles. */
  function goOn(event: KeyboardEvent<HTMLElement>) {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    const boxes = [...(tracks.current?.querySelectorAll("input") ?? [])];
    boxes[boxes.indexOf(event.target as HTMLInputElement) + 1]?.focus();
  }

  const why =
    rip?.state === "pending"
      ? "Once all of them are here and saved, gwhipper names the files and moves the album to your library. It can't be changed here after that."
      : "Optional for now. Until all of them are here, the album waits under Pending instead of going to your library.";
  return (
    <Dialog title={title} onClose={onClose}>
      <form
        ref={form}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          withDetails((details) => run(() => onSave(details, Boolean(found))));
        }}
      >
        <Field
          label="Album"
          maxLength={300}
          autoComplete="off"
          value={draft.album}
          error={problems.album}
          onChange={(e) => change({ album: e.target.value })}
        />
        {!draft.various && (
          <Field
            label="Artist"
            maxLength={300}
            autoComplete="off"
            value={draft.artist}
            error={problems.artist}
            onChange={(e) => change({ artist: e.target.value })}
          />
        )}
        <div className="year-and-disc">
          <Field
            label="Year (optional)"
            inputMode="numeric"
            maxLength={4}
            autoComplete="off"
            value={draft.year}
            error={problems.year}
            onChange={(e) => change({ year: e.target.value })}
          />
          <div className="field" role="group" aria-labelledby={`${id}-disc`}>
            <span className="label" id={`${id}-disc`}>
              Disc (optional)
            </span>
            <div className="disc-of">
              {(["disc_number", "disc_total"] as const).map((name) => (
                <span key={name}>
                  {name === "disc_total" && "of"}
                  <input
                    aria-label={name === "disc_total" ? "Number of discs" : "Disc number"}
                    aria-invalid={problems.disc ? true : undefined}
                    aria-describedby={problems.disc && `${id}-disc-error`}
                    inputMode="numeric"
                    maxLength={2}
                    autoComplete="off"
                    value={draft[name]}
                    onChange={(e) => change({ [name]: e.target.value })}
                  />
                </span>
              ))}
            </div>
            {problems.disc && (
              <p className="error" id={`${id}-disc-error`}>
                <Icon name="warning" />
                <span>{problems.disc}</span>
              </p>
            )}
          </div>
        </div>
        <Switch
          label="Each track has its own artist"
          hint="For compilations. The album goes under Various Artists."
          on={draft.various}
          onChange={(various) => change({ various })}
        />
        <fieldset aria-describedby={`${id}-why`}>
          <legend>{draft.various ? "Track titles and artists" : "Track titles"}</legend>
          <p className="quiet" id={`${id}-why`}>
            {why}
          </p>
          <PasteList
            count={count}
            onUse={(titles) => {
              change({
                tracks: draft.tracks.map((t, n) => ({ ...t, title: titles[n] ?? t.title })),
              });
              tracks.current?.querySelector("input")?.focus();
            }}
          />
          <ol className={draft.various ? "titles with-artists" : "titles"} ref={tracks}>
            {draft.tracks.map((track, n) => (
              // oxlint-disable-next-line react/no-array-index-key -- tracks never change places
              <li key={n}>
                <span className="quiet" aria-hidden="true">
                  {n + 1}.
                </span>
                <input
                  aria-label={`Title of track ${n + 1}`}
                  placeholder="Title"
                  maxLength={300}
                  autoComplete="off"
                  value={track.title}
                  onKeyDown={goOn}
                  onChange={(e) => changeTrack(n, { title: e.target.value })}
                />
                {draft.various && (
                  <input
                    aria-label={`Artist of track ${n + 1}`}
                    placeholder="Artist"
                    maxLength={300}
                    autoComplete="off"
                    value={track.artist}
                    onKeyDown={goOn}
                    onChange={(e) => changeTrack(n, { artist: e.target.value })}
                  />
                )}
              </li>
            ))}
          </ol>
        </fieldset>
        <div role="status">
          <HaveNotice folder={found} />
        </div>
        {changedOptions && <p>The rip options you changed are kept for this rip.</p>}
        {notice}
        <div className="actions foot">
          <button type="submit" className="primary" disabled={busy}>
            {rip ? "Save" : found ? "Rip anyway" : "Rip"}
          </button>
          {onOptions && (
            <button type="button" onClick={() => withDetails(() => onOptions(draft))}>
              Rip options
            </button>
          )}
          {onBack && (
            <button type="button" onClick={() => onBack(draft)}>
              {back}
            </button>
          )}
          <button type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/** Fills in many titles at once, such as from a website. */
function PasteList({ count, onUse }: { count: number; onUse: (titles: string[]) => void }) {
  const [text, setText] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);
  const opened = text !== null;
  const id = useId();
  useEffect(() => {
    if (opened) box.current?.focus();
  }, [opened]);

  function use() {
    const titles = readList(text ?? "");
    if (titles.length === 0) setProblem("Paste the titles first.");
    else if (titles.length > count) {
      setProblem(`This list has ${titles.length} lines, but the disc has ${count} tracks.`);
    } else {
      setText(null);
      setProblem("");
      onUse(titles);
      return;
    }
    box.current?.focus();
  }

  if (!opened) {
    return (
      <div className="actions paste">
        <button type="button" onClick={() => setText("")}>
          Paste a list
        </button>
      </div>
    );
  }
  return (
    <div className="field paste">
      <label htmlFor={id}>List of titles</label>
      <p className="hint" id={`${id}-hint`}>
        One line for each track. Numbers at the start are removed.
      </p>
      <textarea
        id={id}
        ref={box}
        rows={6}
        value={text}
        aria-invalid={problem ? true : undefined}
        aria-describedby={problem ? `${id}-hint ${id}-error` : `${id}-hint`}
        onChange={(e) => setText(e.target.value)}
      />
      {problem && (
        <p className="error" id={`${id}-error`}>
          <Icon name="warning" />
          <span>{problem}</span>
        </p>
      )}
      <div className="actions">
        <button type="button" onClick={use}>
          Use these titles
        </button>
        <button
          type="button"
          onClick={() => {
            setText(null);
            setProblem("");
          }}
        >
          Close the list
        </button>
      </div>
    </div>
  );
}
