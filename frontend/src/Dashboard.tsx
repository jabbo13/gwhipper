import { useState } from "react";
import { api, type Drive, type SimulatedAction, type Status } from "./api";
import { DriveDialog } from "./DriveDialog";
import { PageHeading } from "./Field";
import { PasswordDialog } from "./PasswordDialog";
import { useDrives } from "./useDrives";
import { driveName, errorWords, modelName, showOffset, stateHelp, stateWords } from "./words";

export function Dashboard({ status, onSignedOut }: { status: Status; onSignedOut: () => void }) {
  const { drives, connected, announcement } = useDrives(onSignedOut);
  const [editing, setEditing] = useState<Drive | null>(null);
  const [changingPassword, setChangingPassword] = useState(false);
  const [problem, setProblem] = useState("");

  async function signOut() {
    try {
      await api.signOut();
      onSignedOut();
    } catch (error) {
      setProblem(errorWords(error));
    }
  }

  return (
    <>
      <header>
        <span className="brand">gwhipper</span>
        {!status.login_disabled && (
          <div className="actions">
            <button type="button" onClick={() => setChangingPassword(true)}>
              Change password
            </button>
            <button type="button" onClick={signOut}>
              Sign out
            </button>
          </div>
        )}
      </header>
      {status.login_disabled && (
        <section aria-label="Security warning">
          <p className="notice">
            <strong>Sign-in is turned off.</strong> Anyone on your network can use gwhipper and
            change its settings.
          </p>
        </section>
      )}
      <main>
        <PageHeading>Drives</PageHeading>
        <div role="status">
          {!connected && <p className="notice">Connection lost. Reconnecting…</p>}
        </div>
        {problem && <p role="alert">{problem}</p>}
        {drives?.length === 0 && <NoDrives />}
        {drives && drives.length > 0 && (
          <ul className="drives">
            {drives.map((drive) => (
              <li key={drive.id}>
                <DriveCard
                  drive={drive}
                  simulated={status.simulated}
                  onEdit={() => setEditing(drive)}
                />
              </li>
            ))}
          </ul>
        )}
        {status.simulated && drives && <Replug />}
      </main>
      <div className="visually-hidden" role="status" data-testid="announcements">
        {announcement}
      </div>
      {editing && <DriveDialog drive={editing} onClose={() => setEditing(null)} />}
      {changingPassword && (
        <PasswordDialog
          minPassword={status.min_password}
          onClose={() => setChangingPassword(false)}
        />
      )}
    </>
  );
}

function NoDrives() {
  return (
    <div className="card">
      <h2>No drives found</h2>
      <p>
        Check that a drive is connected and switched on, and that it's listed in your Docker
        configuration. New drives appear here by themselves.
      </p>
    </div>
  );
}

function DriveCard({
  drive,
  simulated,
  onEdit,
}: {
  drive: Drive;
  simulated: boolean;
  onEdit: () => void;
}) {
  const state = stateWords[drive.state];
  const name = driveName(drive);
  return (
    <article className={`card state-${drive.state}`} aria-label={name}>
      <h2>{name}</h2>
      <p className="state">
        <span aria-hidden="true" className="symbol">
          {state.symbol}
        </span>
        <span>{state.label}</span>
      </p>
      {stateHelp[drive.state] && <p>{stateHelp[drive.state]}</p>}
      <dl>
        {drive.name && <Detail term="Model">{modelName(drive)}</Detail>}
        {drive.location && <Detail term="Location">{drive.location}</Detail>}
        {drive.device && <Detail term="Device">{drive.device}</Detail>}
        <Detail term="Serial number">{drive.serial ?? "None reported"}</Detail>
        <Detail term="Read offset">
          {drive.read_offset === null ? "Not set" : showOffset(drive.read_offset)}
        </Detail>
      </dl>
      {drive.needs_setup && (
        <p className="needs-setup">
          <strong>Needs setup.</strong> Set its read offset before ripping.
        </p>
      )}
      <button type="button" className={drive.needs_setup ? "primary" : ""} onClick={onEdit}>
        {drive.needs_setup ? "Set up" : "Edit"}
        <span className="visually-hidden"> {name}</span>
      </button>
      {simulated && drive.serial && drive.device && <Simulate serial={drive.serial} name={name} />}
    </article>
  );
}

function Detail({ term, children }: { term: string; children: string }) {
  return (
    <div>
      <dt>{term}</dt>
      <dd>{children}</dd>
    </div>
  );
}

const simulatedActions: [SimulatedAction, string][] = [
  ["insert", "Insert an audio CD"],
  ["insert-data", "Insert a data disc"],
  ["open", "Open the tray"],
  ["close", "Close the empty tray"],
  ["unplug", "Unplug"],
];

function Simulate({ serial, name }: { serial: string; name: string }) {
  return (
    <details>
      <summary>
        Pretend to…<span className="visually-hidden"> do something with {name}</span>
      </summary>
      <div className="actions">
        {simulatedActions.map(([action, label]) => (
          <button key={action} type="button" onClick={() => api.simulate(serial, action)}>
            {label}
          </button>
        ))}
      </div>
    </details>
  );
}

function Replug() {
  return (
    <section className="card">
      <h2>Demo mode</h2>
      <p>These drives are simulated. No real drive is being used.</p>
      <button
        type="button"
        onClick={() =>
          Promise.allSettled(
            Array.from({ length: 16 }, (_, n) =>
              api.simulate(`SIM${String(n).padStart(4, "0")}`, "plug"),
            ),
          )
        }
      >
        Plug in every simulated drive
      </button>
    </section>
  );
}
