import { useState } from "react";
import type { Drive } from "./api";
import { Demo } from "./Demo";
import { Disc } from "./Disc";
import { DriveDetails, DriveDialog } from "./DriveDialog";
import { PageHeading } from "./Field";
import { Icon } from "./Icon";
import {
  actionWords,
  cardWords,
  connectedWords,
  driveName,
  driveWhere,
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
                name={nameAmong(drive, drives)}
                detailed={drives.length === 1}
                onEdit={() => setEditing(drive)}
              />
            </li>
          ))}
        </ul>
      )}
      {simulated && drives && <Demo drives={drives} />}
      {editing && drives && (
        <DriveDialog
          drive={editing}
          name={nameAmong(editing, drives)}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  );
}

const cardId = (drive: Drive) => `drive-${drive.id}`;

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
          {waiting[0] && named.length === 0 && (
            <button type="button" className="link" onClick={() => show(waiting[0]!)}>
              {waiting.length === 1 ? "Show it" : "Show the first one"}
            </button>
          )}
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
  name,
  detailed,
  onEdit,
}: {
  drive: Drive;
  name: string;
  detailed: boolean;
  onEdit: () => void;
}) {
  const { main, state, help } = cardWords(drive);
  const urgent = drive.needs_setup && !["cant_open", "not_connected"].includes(drive.state);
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
        <h2>{driveName(drive)}</h2>
        {(!detailed || drive.location) && <p className="quiet where">{driveWhere(drive)}</p>}
        <div className="card-state">
          <p className="main-words">{main}</p>
          {state && <p>{state}</p>}
          {help && <p>{help}</p>}
        </div>
        {detailed && <DriveDetails drive={drive} inCard />}
        <button type="button" className={urgent ? "primary" : "calm"} onClick={onEdit}>
          {!urgent && <Icon name="settings" />}
          <span>
            {actionWords(drive)}
            <span className="visually-hidden"> for {name}</span>
          </span>
        </button>
      </div>
    </article>
  );
}
