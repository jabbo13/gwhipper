import { type CSSProperties, useState } from "react";
import { api, type Drive, type Release, type RipOptions, type StartRip } from "./api";
import { Demo } from "./Demo";
import { Disc } from "./Disc";
import { type CardAction, cardId, DriveCard } from "./DriveCard";
import { DriveDialog } from "./DriveDialog";
import { PageHeading } from "./Field";
import { Icon } from "./Icon";
import {
  CancelDialog,
  DeleteDialog,
  HaveDialog,
  OptionsDialog,
  ProblemDialog,
  ReleaseDialog,
  RetryDialog,
  TracksDialog,
} from "./RipDialogs";
import { useSettings } from "./useSettings";
import {
  alreadyHave,
  connectedWords,
  discSize,
  errorWords,
  nameAmong,
  needsYou,
  waitingWords,
} from "./words";

/** More names than this no longer fit in the space kept for them. */
const NAMES_SHOWN = 3;

/** Names only help if someone chose them and they differ. Model names are long and often shared. */
function worthNaming(waiting: Drive[]): boolean {
  const names = new Set(waiting.map((drive) => drive.name));
  return waiting.length <= NAMES_SHOWN && names.size === waiting.length && !names.has("");
}

/** With one or two wide columns, the words go beside the disc. */
const chosenLook = (columns: number) => (columns < 3 ? "columns count-2" : "columns");

/** An open dialog. It belongs to the disc or rip that it was opened for. */
interface Open {
  action: CardAction;
  drive: Drive;
  release?: Release | null;
  /** Rip options set so far, for someone who goes back to the releases. */
  options?: RipOptions | undefined;
}

export function Dashboard({
  drives,
  connected,
  simulated,
}: {
  drives: Drive[] | null;
  connected: boolean;
  simulated: boolean;
}) {
  const [open, setOpen] = useState<Open | null>(null);
  const [problem, setProblem] = useState("");
  const { columns } = useSettings().settings.dashboard;

  async function attempt(action: () => Promise<void>) {
    try {
      await action();
    } catch (error) {
      setProblem(errorWords(error));
    }
  }

  function act(drive: Drive, action: CardAction) {
    const allow_cdr = drive.disc?.is_cdr ?? false;
    const { rip } = drive;
    const already_have = Boolean(drive.disc && alreadyHave(drive.disc));
    if (action === "rip") {
      void attempt(() => api.startRip(drive.id, { allow_cdr, already_have }));
    } else if (action === "unknown") {
      void attempt(() => api.startRip(drive.id, { unknown: true, allow_cdr }));
    } else if (action === "look-up") void attempt(() => api.lookUp(drive.id));
    else if (action === "clear" && rip) void attempt(() => api.clearRip(rip.id));
    else if (action === "keep" && rip) void attempt(() => api.keepRip(rip.id));
    else setOpen({ action, drive });
  }

  return (
    <>
      <PageHeading hidden>Drives</PageHeading>
      <Summary drives={drives} connected={connected} />
      {drives?.length === 0 && <NoDrives />}
      {drives && drives.length > 0 && (
        <ul
          className={`drives ${columns ? chosenLook(columns) : `count-${Math.min(drives.length, 7)}`}`}
          style={columns ? ({ "--columns": columns } as CSSProperties) : undefined}
        >
          {drives.map((drive) => (
            <li key={drive.id}>
              <DriveCard
                drive={drive}
                name={nameAmong(drive, drives)}
                detailed={drives.length === 1 && (!columns || columns === 1)}
                onAction={(action) => act(drive, action)}
              />
            </li>
          ))}
        </ul>
      )}
      {simulated && drives && <Demo drives={drives} />}
      {open && drives && (
        <CardDialog
          key={open.action}
          open={open}
          drives={drives}
          onChange={setOpen}
          onClose={() => setOpen(null)}
        />
      )}
      {problem && <ProblemDialog text={problem} onClose={() => setProblem("")} />}
    </>
  );
}

function CardDialog({
  open,
  drives,
  onChange,
  onClose,
}: {
  open: Open;
  drives: Drive[];
  onChange: (open: Open) => void;
  onClose: () => void;
}) {
  const { action } = open;
  const name = nameAmong(open.drive, drives);
  const usual = useSettings().settings.ripping.options;
  if (action === "settings") {
    return <DriveDialog drive={open.drive} name={name} onClose={onClose} />;
  }

  const now = drives.find((drive) => drive.id === open.drive.id);
  const rip = now?.rip?.id === open.drive.rip?.id ? now?.rip : null;
  if (rip) {
    if (action === "tracks") return <TracksDialog rip={rip} name={name} onClose={onClose} />;
    if (action === "cancel" && rip.state === "ripping") {
      return <CancelDialog rip={rip} onClose={onClose} />;
    }
    if (action === "retry") return <RetryDialog rip={rip} onClose={onClose} />;
    if (action === "delete") return <DeleteDialog rip={rip} onClose={onClose} />;
  }

  const disc = open.drive.disc;
  if (now && disc && !now.rip && now.disc?.id === disc.id) {
    const allow_cdr = disc.is_cdr;
    // What the page shows now, so that nobody rips past a warning they didn't see.
    const have = now.disc.already_have;
    const start = (choice: StartRip) =>
      api.startRip(now.id, {
        ...choice,
        allow_cdr,
        already_have: Boolean(choice.release_id && have[choice.release_id]),
      });
    const only = disc.releases[0];
    const folder = alreadyHave(now.disc);
    if (action === "have" && only && folder) {
      return (
        <HaveDialog
          release={only}
          folder={folder}
          onRip={() => start({ release_id: only.id })}
          onClose={onClose}
        />
      );
    }
    if (action === "release") {
      const { options } = open;
      const changed = options && JSON.stringify(sorted(options)) !== JSON.stringify(sorted(usual));
      return (
        <ReleaseDialog
          drive={now}
          name={name}
          start={open.release}
          changedOptions={Boolean(changed)}
          onRip={(id) =>
            start({ ...(id ? { release_id: id } : { unknown: true }), ...(options && { options }) })
          }
          onOptions={(release) => onChange({ ...open, action: "options", release })}
          onClose={onClose}
        />
      );
    }
    if (action === "options") {
      const release = open.release ?? (disc.releases.length === 1 ? disc.releases[0] : null);
      return (
        <OptionsDialog
          title={`Rip options for ${name}`}
          album={{
            releaseId: release?.id ?? null,
            title: release?.title ?? "Unknown disc",
            artist: release?.artist ?? "",
            size: discSize(disc.track_count, disc.seconds),
          }}
          have={release ? have[release.id] : undefined}
          start={open.options}
          action="Rip with these options"
          onBack={
            disc.releases.length > 1
              ? (options) => onChange({ ...open, action: "release", options })
              : undefined
          }
          onRip={(options) =>
            start(release ? { release_id: release.id, options } : { unknown: true, options })
          }
          onClose={onClose}
        />
      );
    }
  }
  // What this was about is over, such as a rip that finished before it was canceled.
  return (
    <ProblemDialog
      text={`Something changed in ${name} in the meantime. Its card shows where it is now.`}
      onClose={onClose}
    />
  );
}

const sorted = (options: RipOptions) => Object.entries(options).sort();

/** Says which drives need someone. Always the same height, so nothing below it moves. */
function Summary({ drives, connected }: { drives: Drive[] | null; connected: boolean }) {
  const waiting = (drives ?? []).filter(needsYou);
  const named = worthNaming(waiting) ? waiting : [];
  const show = (drive: Drive) => document.getElementById(cardId(drive))?.focus();
  return (
    <div className="summary">
      {drives && drives.length > 0 && (
        <div className="headline">
          <p>{waitingWords(waiting.length, named.length > 0)}</p>
          {named.length > 0 && (
            <div className="names">
              {named.map((drive, n) => (
                <span key={drive.id}>
                  <button type="button" className="link" onClick={() => show(drive)}>
                    {drive.name}
                  </button>
                  {n < named.length - 2 && ","}
                  {n === named.length - 2 && <i>and</i>}
                </span>
              ))}
            </div>
          )}
          {/* The card already stands out. This only saves pressing Tab many times. */}
          {waiting[0] && named.length === 0 && (
            <button type="button" className="link for-keyboards" onClick={() => show(waiting[0]!)}>
              {waiting.length === 1 ? "Show it" : "Show the first one"}
            </button>
          )}
        </div>
      )}
      {/* Only a lost connection is announced: the time left changes too often. */}
      {connected && drives && drives.length > 0 && (
        <p className="quiet">{connectedWords(drives)}</p>
      )}
      <div role="status">
        {!connected && (
          <p className="offline">
            <Icon name="warning" />
            <span>Connection lost. Reconnecting…</span>
          </p>
        )}
      </div>
    </div>
  );
}

function NoDrives() {
  return (
    <div className="card empty">
      <div className="card-body">
        <Disc state="not_connected" />
        <div className="card-text">
          <h2>No drives found</h2>
          <p>
            Check that a drive is connected and switched on, and that it's listed in your Docker
            configuration. After changing that, restart gwhipper.
          </p>
        </div>
      </div>
    </div>
  );
}
