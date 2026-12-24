/** The questions around a rip. */

import { type FormEvent, type ReactNode, useEffect, useId, useState } from "react";
import { api, ApiError, type Drive, type Release, type Rip, type RipOptions, type TrackState } from "./api";
import { Album, Sleeve } from "./Cover";
import { Dialog } from "./Dialog";
import { useFocusOnError } from "./Field";
import { Icon, type IconName } from "./Icon";
import { Introduction } from "./Introduction";
import { fromDraft, RETRIES_ERROR, RipFields, toDraft } from "./RipFields";
import { LiveOutput } from "./OutputText";
import { usePlayer } from "./usePlayer";
import { useSettings } from "./useSettings";
import {
  chosenWords,
  discSize,
  errorWords,
  folderOf,
  isDone,
  lengthWords,
  outcomeWords,
  plural,
  reasonWords,
  releaseFacts,
  releaseHelp,
  shownTracks,
  trackWords,
} from "./words";

/** Runs one action, then closes. If it fails, says why. */
export function useAction(onClose: () => void) {
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  /** The folder in the library that already holds the album, if that's what went wrong. */
  const [found, setFound] = useState<string | undefined>();
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setProblem("");
    try {
      await action();
      onClose();
    } catch (error) {
      const folder = error instanceof ApiError ? error.folder : null;
      if (folder) setFound(folder);
      else setProblem(errorWords(error));
      setBusy(false);
    }
  }
  const notice = <div role="alert">{problem && <p className="error">{problem}</p>}</div>;
  return { run, busy, notice, found, setFound };
}

export function ReleaseDialog({
  drive,
  name,
  start = null,
  changedOptions,
  onRip,
  onOptions,
  others,
  onClose,
}: {
  drive: Drive;
  name: string;
  /** What was chosen before, for someone who comes back from the rip options. */
  start?: Release | null | undefined;
  changedOptions: boolean;
  /** `anyway` means that someone saw that the library may have the album. */
  onRip: (release: Release, anyway: boolean) => Promise<void>;
  onOptions: (release: Release) => void;
  /** What else can be done if none of them is right. */
  others: ReactNode;
  onClose: () => void;
}) {
  const { disc } = drive;
  const releases = disc?.releases ?? [];
  // With only one, there is nothing to choose.
  const only = releases.length === 1 ? releases[0]! : null;
  const [chosen, setChosen] = useState<Release | null>(start ?? only);
  const [missing, setMissing] = useState<{ text: string } | null>(null);
  const { run, busy, notice, found, setFound } = useAction(onClose);
  // What the page shows now, so that nobody rips past a warning they didn't see.
  const folder = found ?? (disc && chosen ? folderOf(disc, chosen) : undefined);
  const form = useFocusOnError(missing);
  const id = useId();
  const same = disc?.same_barcode ?? [];
  const sorted = <T extends Release>(list: T[]) =>
    [...list].sort((a, b) => Number(same.includes(b.id)) - Number(same.includes(a.id)));
  const more = disc?.others;
  // If several match and nothing decides, those are the ones to choose from.
  const wantsMore = Boolean(disc && !more && (disc.suggested || disc.doubt));
  const [unlisted, setUnlisted] = useState(false);
  useEffect(() => {
    if (!wantsMore) return;
    api.listOthers(drive.id).catch(() => setUnlisted(true));
  }, [wantsMore, drive.id]);

  function withChoice(action: (release: Release) => void) {
    if (chosen) action(chosen);
    else setMissing({ text: "Choose a release first." });
  }

  const choice = (release: Release, fact?: ReactNode) => (
    <ReleaseChoice
      key={`${release.id} ${release.disc_number}`}
      group={id}
      release={release}
      checked={chosen?.id === release.id && chosen.disc_number === release.disc_number}
      same={same.includes(release.id)}
      onChoose={() => {
        setChosen(release);
        setMissing(null);
        setFound(undefined);
      }}
    >
      {fact}
    </ReleaseChoice>
  );

  return (
    <Dialog title={`${only && disc?.doubt ? "Check" : "Choose"} the release in ${name}`} onClose={onClose}>
      <p id={`${id}-help`}>
        {disc && releaseHelp(disc)}
      </p>
      <Introduction name="releases">
        <p>
          <strong>What is a release?</strong> The same album is often issued several times, by
          country, year or label. MusicBrainz calls each of these a release. The music on this disc
          is the same whichever you choose, but the names and cover in your files come from it.
        </p>
      </Introduction>
      <form
        ref={form}
        noValidate
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          withChoice((release) => run(() => onRip(release, Boolean(folder))));
        }}
      >
        <fieldset
          role="radiogroup"
          aria-invalid={missing ? true : undefined}
          aria-describedby={missing ? `${id}-help ${id}-missing` : `${id}-help`}
        >
          <legend className="visually-hidden">Release</legend>
          <ul className="releases">
            {sorted(releases).map((release) =>
              choice(
                release,
                <>
                  {disc?.doubt === "barcode" && <Fact name="On your CD" value={disc.barcode} />}
                  {more && more.length > 0 && (
                    <strong className="same">
                      <Icon name="done" />
                      <span>Matches your disc ID</span>
                    </strong>
                  )}
                </>,
              ),
            )}
          </ul>
          {more && more.length > 0 && (
            <>
              <h3>Other releases of this album</h3>
              <ul className="releases">{sorted(more).map((release) => choice(release))}</ul>
            </>
          )}
        </fieldset>
        <p role="status" className={more?.length ? "visually-hidden" : "quiet"}>
          {more && more.length > 0 &&
            `${plural(more.length, "other release")} of this album ${more.length === 1 ? "is" : "are"} listed.`}
          {wantsMore && !unlisted && "Looking for other releases of this album…"}
          {wantsMore && unlisted && "Can't list the album's other releases. You can still search."}
          {more?.length === 0 &&
            "MusicBrainz lists no other release of this album that fits this disc."}
        </p>
        {missing && (
          <p className="error" id={`${id}-missing`}>
            <Icon name="warning" />
            <span>{missing.text}</span>
          </p>
        )}
        {drive.disc && (
          <p>
            <a
              href={`https://musicbrainz.org/cdtoc/${encodeURIComponent(drive.disc.id)}`}
              target="_blank"
              rel="noreferrer"
            >
              {only ? "See it" : "Compare them"} on MusicBrainz (opens in a new tab)
            </a>
          </p>
        )}
        {others}
        <div role="status">
          <HaveNotice folder={folder} />
        </div>
        {changedOptions && <p>The rip options you changed are kept for this rip.</p>}
        {notice}
        <div className="actions foot">
          {/* Pressing them too early still works: it says what is missing and goes there. */}
          <button type="submit" className="primary" disabled={busy} aria-disabled={!chosen}>
            {!chosen
              ? "Choose a release first"
              : folder
                ? "Rip anyway"
                : "Rip this release"}
          </button>
          <button type="button" aria-disabled={!chosen} onClick={() => withChoice(onOptions)}>
            Rip options
          </button>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/** One release to choose from, with what tells it apart. */
export function ReleaseChoice({
  group,
  release,
  checked,
  disabled,
  same,
  onChoose,
  children,
}: {
  group: string;
  release: Release;
  checked: boolean;
  disabled?: boolean;
  /** Whether it has the barcode that is stored on the disc. */
  same?: boolean;
  onChoose: () => void;
  children?: ReactNode;
}) {
  return (
    <li>
      <label>
        <input
          type="radio"
          name={group}
          checked={checked}
          disabled={disabled}
          onChange={onChoose}
        />
        <Sleeve releaseId={release.id} group={release.group} />
        <span className="release">
          <span className="album">
            {release.title}, {release.artist}
          </span>
          <span className="quiet">{releaseFacts(release)}</span>
          <Fact name="Label" value={release.labels.join(", ")} />
          <Fact name="Catalog number" value={release.catalog_numbers.join(", ")} />
          {release.disc_total > 1 && (
            <Fact name="Disc" value={`${release.disc_number} of ${release.disc_total}`} />
          )}
          <Fact name="Barcode" value={release.barcode}>
            {same && (
              <strong className="same">
                <Icon name="done" />
                <span>Same as your CD</span>
              </strong>
            )}
          </Fact>
          {children}
        </span>
      </label>
    </li>
  );
}

/** Says that the library may already have the album. */
export function HaveNotice({ folder }: { folder: string | undefined }) {
  if (!folder) return null;
  return (
    <div className="notice in-dialog">
      <Icon name="question" />
      <p>
        <strong>You may already have this.</strong> In your library: {folder}. Ripping it anyway
        makes a new folder and changes nothing in the old one.
      </p>
    </div>
  );
}

/** The folder that was found, which is too long for a card. */
export function HaveDialog({
  release,
  folder,
  onRip,
  onClose,
}: {
  release: Release;
  folder: string;
  onRip: () => Promise<void>;
  onClose: () => void;
}) {
  const { run, busy, notice } = useAction(onClose);
  return (
    <Dialog title="You may already have this" onClose={onClose}>
      <Album
        releaseId={release.id}
        group={release.group}
        title={release.title}
        artist={release.artist}
      >
        {releaseFacts(release)}
      </Album>
      <p className="after-about">Your music library has this folder:</p>
      <p>
        <code>{folder}</code>
      </p>
      <p className="after-about">
        It may be another edition. Ripping it anyway makes a new folder and changes nothing in the
        old one.
      </p>
      {notice}
      <div className="actions foot">
        <button type="button" className="primary" disabled={busy} onClick={() => run(onRip)}>
          Rip anyway
        </button>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
    </Dialog>
  );
}

export function Fact({
  name,
  value,
  children,
}: {
  name: string;
  value: string;
  children?: ReactNode;
}) {
  return (
    <span className="fact">
      <span className="quiet">{name}</span>{" "}
      <span>
        {value || "None listed"}
        {children}
      </span>
    </span>
  );
}

/** Settings for one rip. A retry starts from the ones that the failed rip had. */
export function OptionsDialog({
  title,
  album,
  have,
  start,
  action,
  onRip,
  back = "Back to releases",
  onBack,
  onClose,
}: {
  title: string;
  album: { releaseId: string | null; group?: string | undefined; title: string; artist: string; size: string };
  /** The folder in the library that may already hold this album. */
  have?: string | undefined;
  start?: RipOptions | undefined;
  action: string;
  /** `anyway` means that someone saw that the library may have the album. */
  onRip: (options: RipOptions, anyway: boolean) => Promise<void>;
  back?: string | undefined;
  /** Returns to where the album was chosen or typed, with the options set so far. */
  onBack?: ((options: RipOptions) => void) | undefined;
  onClose: () => void;
}) {
  const usual = useSettings().settings.ripping.options;
  const [draft, setDraft] = useState(() => toDraft(start ?? usual));
  const [error, setError] = useState<{ text: string } | null>(null);
  const { run, busy, notice, found } = useAction(onClose);
  /** The card or window before this one has already said so. */
  const [told] = useState(have);
  const form = useFocusOnError(error);

  function submit(event: FormEvent) {
    event.preventDefault();
    const options = fromDraft(draft);
    setError(options ? null : { text: RETRIES_ERROR });
    if (options) void run(() => onRip(options, Boolean(have ?? found)));
  }

  return (
    <Dialog title={title} onClose={onClose}>
      <Album
        releaseId={album.releaseId}
        group={album.group}
        title={album.title}
        artist={album.artist}
      >
        {album.size}
      </Album>
      <div role="status">
        <HaveNotice folder={found ?? (have === told ? undefined : have)} />
      </div>
      <p className="after-about">
        These apply to this rip only. Your usual settings stay the same.
      </p>
      <form ref={form} onSubmit={submit} noValidate>
        <RipFields draft={draft} usual={usual} retriesError={error?.text} onChange={setDraft} />
        {notice}
        <div className="actions foot">
          <button type="submit" className="primary" disabled={busy}>
            {found ? "Rip anyway" : action}
          </button>
          {onBack && (
            <button
              type="button"
              onClick={() => {
                const usable = { ...draft, max_retries: toDraft(usual).max_retries };
                onBack(fromDraft(draft) ?? fromDraft(usable) ?? usual);
              }}
            >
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

export function ConfirmDialog({
  title,
  children,
  action,
  keep,
  look = "danger",
  onConfirm,
  onClose,
}: {
  title: string;
  children: ReactNode;
  action: string;
  keep: string;
  look?: "danger" | "primary";
  onConfirm: () => Promise<void>;
  onClose: () => void;
}) {
  const { run, busy, notice } = useAction(onClose);
  return (
    <Dialog title={title} onClose={onClose}>
      {children}
      {notice}
      <div className="actions foot">
        <button type="button" className={look} disabled={busy} onClick={() => run(onConfirm)}>
          {action}
        </button>
        <button type="button" onClick={onClose}>
          {keep}
        </button>
      </div>
    </Dialog>
  );
}

export function CancelDialog({ rip, onClose }: { rip: Rip; onClose: () => void }) {
  const done = rip.tracks.filter((track) => track.state === "ripped").length;
  return (
    <ConfirmDialog
      title="Cancel this rip?"
      action={done ? "Cancel rip and delete tracks" : "Cancel rip"}
      keep="Keep ripping"
      onConfirm={() => api.cancelRip(rip.id)}
      onClose={onClose}
    >
      {done ? (
        <p>
          {rip.title} in {rip.drive_name}: {done} of {rip.tracks.length} tracks{" "}
          {done === 1 ? "is" : "are"} done. Canceling{" "}
          <strong>{done === 1 ? "deletes it" : "deletes all of them"}</strong>, and this can't be
          undone. To get {done === 1 ? "it" : "them"} back, you'd have to rip the whole CD again.
        </p>
      ) : (
        <p>
          {rip.title} in {rip.drive_name}: no track is done yet, so nothing you'd want to keep is
          lost.
        </p>
      )}
    </ConfirmDialog>
  );
}

export function DeleteDialog({ rip, onClose }: { rip: Rip; onClose: () => void }) {
  return (
    <ConfirmDialog
      title={rip.state === "pending" ? "Delete this rip?" : "Delete this failed rip?"}
      action={rip.has_files ? "Delete files" : "Delete"}
      keep="Don't delete"
      onConfirm={() => api.deleteRip(rip.id)}
      onClose={onClose}
    >
      <p>
        {rip.has_files ? (
          <>
            <strong>This deletes every file from this rip of {rip.title}</strong>, and it can't be
            undone.
          </>
        ) : (
          <>This rip of {rip.title} left no files. It will be taken off the list.</>
        )}
      </p>
    </ConfirmDialog>
  );
}

const trackIcons: Partial<Record<TrackState, IconName>> = {
  ripping: "drives",
  ripped: "done",
  accurate: "done",
  no_match: "question",
  failed: "failed",
};

/** Without an icon, its space stays, so that the words line up. */
function TrackIcon({ state }: { state: TrackState }) {
  const name = trackIcons[state];
  return name ? <Icon name={name} /> : <span className="icon" />;
}

export function TracksDialog({
  rip,
  name,
  onClose,
}: {
  rip: Rip;
  name: string;
  onClose: () => void;
}) {
  const finished = isDone(rip);
  // Someone who is watching a rip keeps its output when it ends.
  const [watching] = useState(rip.state === "ripping");
  const summary =
    rip.state === "ripping"
      ? "Whether tracks are accurate is checked at the end. You can listen to them after that."
      : finished
        ? `Rip finished. ${outcomeWords(rip.tracks)}.${
            rip.state === "pending" ? " It waits under Pending until every track has its names." : ""
          }`
        : `${reasonWords(rip)}.`;
  return (
    <Dialog title={watching ? `Rip progress in ${name}` : `Tracks in ${name}`} wide onClose={onClose}>
      <Album
        releaseId={rip.release_id}
        group={rip.release_group}
        title={rip.title}
        artist={rip.artist}
        also={chosenWords(rip)}
      >
        {summary}
      </Album>
      {finished && (
        <Introduction name="accuraterip">
          <p>
            <strong>What is AccurateRip?</strong> A database of other people's rips. “Accurate”
            means that yours is identical to theirs. “Doesn't match” can mean a reading error, or
            just a release that nobody has added yet. “Not in the database” means that there is
            nothing to compare with.
          </p>
        </Introduction>
      )}
      <Tracks rip={rip} />
      {watching && <LiveOutput rip={rip} />}
      <div className="actions foot">
        <button type="button" className="primary" onClick={onClose}>
          Close
        </button>
      </div>
    </Dialog>
  );
}

/** The tracks of a rip and how they turned out, with a player if there are files. */
export function Tracks({ rip, hasTracks }: { rip: Rip; hasTracks?: boolean }) {
  const { available, button, player } = usePlayer(rip, hasTracks);
  return (
    <>
      <div className={player ? "with-player" : undefined}>
        <table>
          <thead>
            <tr>
              <th scope="col">Track</th>
              <th scope="col">{isDone(rip) ? "AccurateRip" : "Status"}</th>
              <th scope="col">Length</th>
            </tr>
          </thead>
          <tbody>
            {shownTracks(rip).map((track) => (
              <tr key={track.number} className={`track-${track.state}`}>
                <td>
                  <span className="track-name">
                    {available && button(track)}
                    <span>
                      {track.number}. {track.title}
                    </span>
                  </span>
                </td>
                <td>
                  <span className="track-state">
                    <TrackIcon state={track.state} />
                    <span>
                      {trackWords[track.state]}
                      {track.state === "ripping" && rip.attempt > 1 && `, try ${rip.attempt}`}
                    </span>
                  </span>
                </td>
                <td>{lengthWords(track.seconds)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {player}
    </>
  );
}

/** Says why something that was pressed didn't happen. */
export function ProblemDialog({ text, onClose }: { text: string; onClose: () => void }) {
  return (
    <Dialog title="That didn't work" onClose={onClose}>
      <p>{text}</p>
      <div className="actions foot">
        <button type="button" className="primary" onClick={onClose}>
          Close
        </button>
      </div>
    </Dialog>
  );
}

export const ripSize = (rip: Rip) =>
  discSize(
    rip.tracks.length,
    rip.tracks.reduce((sum, track) => sum + track.seconds, 0),
  );

/** Tries a failed or interrupted rip again. */
export function RetryDialog({ rip, onClose }: { rip: Rip; onClose: () => void }) {
  const action = retryWords(rip);
  return (
    <OptionsDialog
      title={`${action}: ${rip.title}`}
      album={{
        releaseId: rip.release_id,
        group: rip.release_group,
        title: rip.title,
        artist: rip.artist,
        size: `${reasonWords(rip)}.`,
      }}
      start={rip.options}
      action={action}
      onRip={(options) => api.retryRip(rip.id, options)}
      onClose={onClose}
    />
  );
}

/** An interrupted rip did nothing wrong, so it isn't a retry. */
export const retryWords = (rip: Rip) => (rip.state === "interrupted" ? "Start again" : "Retry");
