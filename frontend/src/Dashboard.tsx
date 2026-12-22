import { useState } from "react";
import type { Drive } from "./api";
import { Demo } from "./Demo";
import { Disc } from "./Disc";
import { DriveDetails, DriveDialog } from "./DriveDialog";
import { PageHeading } from "./Field";
import { Icon } from "./Icon";
import {
  cardWords,
  connectedWords,
  driveName,
  driveWhere,
  needsYou,
  waitingWords,
} from "./words";

/** More names than this no longer fit in the space kept for them. */
const NAMES_SHOWN = 3;

export function Dashboard({
  drives,
  connected,
  simulated,
}: {
  drives: Drive[] | null;
  connected: boolean;
  simulated: boolean;
}) {
  const [editing, setEditing] = useState<Drive | null>(null);
  return (
    <>
      <PageHeading hidden>Drives</PageHeading>
      <Summary drives={drives} connected={connected} />
      {drives?.length === 0 && <NoDrives />}
      {drives && drives.length > 0 && (
        <ul className={`drives count-${Math.min(drives.length, 7)}`}>
          {drives.map((drive) => (
            <li key={drive.id}>
              <DriveCard
                drive={drive}
                detailed={drives.length === 1}
                onEdit={() => setEditing(drive)}
              />
            </li>
          ))}
        </ul>
      )}
      {simulated && drives && <Demo drives={drives} />}
      {editing && <DriveDialog drive={editing} onClose={() => setEditing(null)} />}
    </>
  );
}

const cardId = (drive: Drive) => `drive-${drive.id}`;

/** Says which drives need someone. Always the same height, so nothing below it moves. */
function Summary({ drives, connected }: { drives: Drive[] | null; connected: boolean }) {
  const waiting = (drives ?? []).filter(needsYou);
  const named = waiting.length <= NAMES_SHOWN ? waiting : [];
  return (
    <div className="summary">
      {drives && drives.length > 0 && (
        <div className="headline">
          <p>{waitingWords(waiting.length, named.length > 0)}</p>
          {named.map((drive) => (
            <button
              key={drive.id}
              type="button"
              className="link"
              onClick={() => document.getElementById(cardId(drive))?.focus()}
            >
              {driveName(drive)}
            </button>
          ))}
        </div>
      )}
      <div role="status">
        {connected ? (
          drives && drives.length > 0 && <p className="quiet">{connectedWords(drives)}</p>
        ) : (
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
      <Disc state="not_connected" />
      <div className="card-text">
        <h2>No drives found</h2>
        <p>
          Check that a drive is connected and switched on, and that it's listed in your Docker
          configuration. After changing that, restart gwhipper.
        </p>
      </div>
    </div>
  );
}

function DriveCard({
  drive,
  detailed,
  onEdit,
}: {
  drive: Drive;
  detailed: boolean;
  onEdit: () => void;
}) {
  const name = driveName(drive);
  const { main, state, help } = cardWords(drive);
  const look =
    drive.state === "cant_open"
      ? "problem"
      : drive.state === "not_connected"
        ? "away"
        : needsYou(drive)
          ? "needs-you"
          : "";
  return (
    <article id={cardId(drive)} className={`card ${look}`} aria-label={name} tabIndex={-1}>
      <Disc state={drive.state} />
      <div className="card-text">
        <h2>{name}</h2>
        <p className="quiet where">{driveWhere(drive)}</p>
        <p className="main-words">{main}</p>
        {state && <p>{state}</p>}
        {help && <p>{help}</p>}
        {detailed && <DriveDetails drive={drive} withOffset />}
        <button type="button" className={drive.needs_setup ? "primary" : ""} onClick={onEdit}>
          {drive.needs_setup ? "Set up" : "Edit"}
          <span className="visually-hidden"> {name}</span>
        </button>
      </div>
    </article>
  );
}
