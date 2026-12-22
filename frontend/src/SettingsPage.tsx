import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import {
  type AlertKind,
  api,
  type Appearance,
  type Drive,
  type Folder,
  type RipSettings,
  type Status,
} from "./api";
import { Choices, Switch } from "./Choices";
import { Disc } from "./Disc";
import { Field, PageHeading, useFocusOnError } from "./Field";
import { Icon } from "./Icon";
import { PasswordDialog } from "./PasswordDialog";
import { fromDraft, RETRIES_ERROR, type RipDraft, RipFields, toDraft } from "./RipFields";
import type { SettingsPageName } from "./route";
import { inOrder, useSaving, useSettings } from "./useSettings";
import {
  alertWords,
  errorWords,
  folderWords,
  highlightWords,
  nameAmong,
  themeWords,
} from "./words";

const tabs: [SettingsPageName, string][] = [
  ["ripping", "Ripping"],
  ["files", "Files"],
  ["alerts", "Alerts"],
  ["dashboard", "Dashboard"],
  ["appearance", "Appearance"],
  ["sign-in", "Sign-in"],
];

export function SettingsPage({
  section,
  status,
  drives,
  onAppearance,
}: {
  section: SettingsPageName;
  status: Status;
  drives: Drive[] | null;
  onAppearance: (appearance: Appearance) => void;
}) {
  const pages: Record<SettingsPageName, ReactNode> = {
    ripping: <RippingSettings />,
    files: <FileSettings />,
    alerts: <AlertSettings />,
    dashboard: <DashboardSettings drives={drives ?? []} />,
    appearance: <AppearanceSettings look={status.appearance} onAppearance={onAppearance} />,
    "sign-in": <SignInSettings status={status} />,
  };
  return (
    <div className="settings">
      <PageHeading>Settings</PageHeading>
      {status.login_disabled && (
        <section aria-label="Security warning" className="notice">
          <Icon name="warning" />
          <p>
            <strong>Sign-in is turned off.</strong> Anyone on your network can use gwhipper and
            change its settings.
          </p>
        </section>
      )}
      <nav className="tabs" aria-label="Settings">
        {tabs.map(([name, words]) => (
          <a
            key={name}
            href={`#/settings/${name}`}
            aria-current={name === section ? "page" : undefined}
          >
            {words}
          </a>
        ))}
      </nav>
      {pages[section]}
    </div>
  );
}

/** Says that a change was saved, or why it wasn't. */
function SaveNote({ saved, problem }: { saved: string; problem: string }) {
  return (
    <>
      <p role="status" className="quiet save-note">
        {saved}
      </p>
      <div role="alert">{problem && <p className="error">{problem}</p>}</div>
    </>
  );
}

function RippingSettings() {
  const { settings, change } = useSettings();
  const { ripping } = settings;
  const { save, saved, problem } = useSaving();
  // Only what is being typed. Everything else comes from the saved settings.
  const [retries, setRetries] = useState<string | null>(null);
  const [error, setError] = useState("");
  const draft = toDraft(ripping.options);

  const store = (next: RipSettings) => save(() => change({ ripping: next }, () => api.saveRipping(next)));

  function update(next: RipDraft) {
    if (next.max_retries !== (retries ?? draft.max_retries)) {
      setRetries(next.max_retries);
      return;
    }
    const options = fromDraft({ ...next, max_retries: draft.max_retries });
    if (options) void store({ ...ripping, options });
  }

  function saveRetries() {
    if (retries === null) return;
    const options = fromDraft({ ...draft, max_retries: retries });
    setError(options ? "" : RETRIES_ERROR);
    if (!options) return;
    setRetries(null);
    if (options.max_retries !== ripping.options.max_retries) void store({ ...ripping, options });
  }

  return (
    <section aria-labelledby="ripping">
      <h2 id="ripping">Ripping</h2>
      <p className="quiet">Used for every rip. “Rip options” on a card changes them for one rip.</p>
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          saveRetries();
        }}
      >
        <RipFields
          draft={retries === null ? draft : { ...draft, max_retries: retries }}
          retriesError={error}
          onChange={update}
          onRetriesDone={saveRetries}
        />
      </form>
      <div className="switches">
        <Switch
          label="Rip CD-Rs without asking"
          hint="Normally gwhipper asks first, because rips of recorded discs often can't be verified."
          on={ripping.cdr_without_asking}
          onChange={(cdr_without_asking) => store({ ...ripping, cdr_without_asking })}
        />
      </div>
      <SaveNote saved={saved} problem={problem} />
    </section>
  );
}

function FileSettings() {
  const { settings, change } = useSettings();
  const { ripping } = settings;
  const { save, saved, problem: notSaved } = useSaving();
  const [folders, setFolders] = useState<{ finished: Folder; failed: Folder } | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    api.folders().then(setFolders, (error) => setProblem(errorWords(error)));
  }, []);
  return (
    <>
      <section aria-labelledby="folders">
        <h2 id="folders">Folders</h2>
        <p className="quiet">Chosen in your Docker configuration.</p>
        {folders && (
          <>
            <FolderBox title="Finished rips" folder={folders.finished} />
            <FolderBox title="Failed rips" folder={folders.failed} />
          </>
        )}
        <div role="alert">{problem && <p className="error">{problem}</p>}</div>
      </section>
      <section aria-labelledby="names">
        <h2 id="names">Names</h2>
        <p className="quiet">whipper's standard naming. For example:</p>
        <div className="panel">
          <code>album/Ida Vance - Paper Moons/01. Ida Vance - Paper Moons.flac</code>
        </div>
        <div className="switches">
          <Switch
            label="Mark incomplete rips"
            hint="Adds “(incomplete)” to the folder's name when you keep a failed rip that has missing tracks."
            on={ripping.mark_incomplete}
            onChange={(mark_incomplete) => {
              const next = { ...ripping, mark_incomplete };
              void save(() => change({ ripping: next }, () => api.saveRipping(next)));
            }}
          />
        </div>
        <SaveNote saved={saved} problem={notSaved} />
      </section>
    </>
  );
}

function FolderBox({ title, folder }: { title: string; folder: Folder }) {
  return (
    <div className="panel">
      <h3>{title}</h3>
      <p>
        <code>{folder.path}</code>
      </p>
      <p className={folder.problem ? "error" : "with-icon"}>
        <Icon name={folder.problem ? "warning" : "done"} />
        <span>{folderWords(folder)}</span>
      </p>
    </div>
  );
}

const SERVICES = "https://appriseit.com/services/";

function AlertSettings() {
  const { settings, change, reload } = useSettings();
  const { alerts, alert_service: service } = settings;
  const [editing, setEditing] = useState(false);
  const forService = useSaving();
  const forSwitches = useSaving();

  function set(kind: AlertKind, on: boolean) {
    const next = { ...alerts, [kind]: on };
    void forSwitches.save(() => change({ alerts: next }, () => api.saveAlerts(next)));
  }

  return (
    <>
      <section aria-labelledby="service">
        <h2 id="service">Alert service</h2>
        <p className="quiet">Where gwhipper sends messages when you're away from the drives.</p>
        {service && !editing ? (
          <>
            <div className="panel">
              <h3>{service}</h3>
              <p className="with-icon">
                <Icon name="done" />
                <span>Connected. Its address is kept secret and isn't shown again.</span>
              </p>
            </div>
            <div className="actions">
              <button
                type="button"
                className="primary"
                onClick={() => forService.save(api.testAlert, "Test sent. Check that it arrived.")}
              >
                Send a test
              </button>
              <button type="button" onClick={() => setEditing(true)}>
                Replace
              </button>
              <button
                type="button"
                onClick={() =>
                  forService.save(async () => {
                    await api.disconnectAlerts();
                    await reload();
                  }, "Removed. No more alerts will be sent.")
                }
              >
                Remove
              </button>
            </div>
          </>
        ) : (
          <ServiceForm
            onDone={async () => {
              await reload();
              setEditing(false);
            }}
            onCancel={service ? () => setEditing(false) : undefined}
          />
        )}
        <SaveNote {...forService} />
      </section>
      <section aria-labelledby="kinds">
        <h2 id="kinds">Send an alert when</h2>
        {!service && <p className="quiet">These start working once a service is connected.</p>}
        <div className="switches">
          {(Object.entries(alertWords) as [AlertKind, [string, string]][]).map(
            ([kind, [label, hint]]) => (
              <Switch
                key={kind}
                label={label}
                hint={hint}
                on={alerts[kind]}
                onChange={(on) => set(kind, on)}
              />
            ),
          )}
        </div>
        <SaveNote {...forSwitches} />
      </section>
    </>
  );
}

function ServiceForm({
  onDone,
  onCancel,
}: {
  onDone: () => Promise<void>;
  onCancel?: (() => void) | undefined;
}) {
  const [address, setAddress] = useState("");
  const [error, setError] = useState<{ text: string } | null>(null);
  const form = useFocusOnError(error);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!address.trim()) {
      setError({ text: "Enter the service's address." });
      return;
    }
    try {
      await api.connectAlerts(address);
      await onDone();
    } catch (problem) {
      setError({ text: errorWords(problem) });
    }
  }

  return (
    <form ref={form} onSubmit={submit} noValidate>
      <Field
        label="Service address"
        hint={
          <>
            gwhipper uses Apprise, which can reach over 100 services, such as Pushover, ntfy, Discord and
            email. Find yours in{" "}
            <a href={SERVICES} target="_blank" rel="noreferrer">
              Apprise's list of services (opens in a new tab)
            </a>{" "}
            and enter its address, such as <code>pover://user_key@token</code>. Don't share it with
            anyone: it can contain your private keys.
          </>
        }
        value={address}
        error={error?.text}
        onChange={(e) => setAddress(e.target.value)}
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        maxLength={2000}
      />
      <div className="actions">
        <button type="submit" className="primary">
          Connect
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}

/** The letter keeps "Automatic" first: names that are numbers would be sorted before it. */
const columnWords = {
  auto: "Automatic",
  c1: "1",
  c2: "2",
  c3: "3",
  c4: "4",
  c5: "5",
  c6: "6",
};
type ColumnChoice = keyof typeof columnWords;

function DashboardSettings({ drives }: { drives: Drive[] }) {
  const { settings, change } = useSettings();
  const { save, saved, problem } = useSaving();
  const introductions = useSaving();
  const forColumns = useSaving();
  const hidden = settings.hidden_introductions.length;
  function setColumns(choice: ColumnChoice) {
    const dashboard = { columns: choice === "auto" ? null : Number(choice.slice(1)) };
    void forColumns.save(() => change({ dashboard }, () => api.saveDashboard(dashboard)));
  }
  const { columns } = settings.dashboard;

  return (
    <>
      <section aria-labelledby="layout">
        <h2 id="layout">Layout</h2>
        <Choices
          title="Columns"
          hint="How many drives are side by side. Windows that are too narrow show fewer. Automatic depends on how many drives you have."
          words={columnWords}
          value={columns ? (`c${columns}` as ColumnChoice) : "auto"}
          onChoose={setColumns}
        />
        <SaveNote {...forColumns} />
      </section>
      <section aria-labelledby="order">
        <h2 id="order">Order of drives</h2>
        <DriveOrder
          drives={drives.filter((drive) => drive.saved)}
          nameOf={(drive) => nameAmong(drive, drives)}
          onOrder={(ids, words) => save(() => inOrder(() => api.orderDrives(ids)), words)}
        />
        <SaveNote saved={saved} problem={problem} />
      </section>
      <section aria-labelledby="introductions">
        <h2 id="introductions">Introductions</h2>
        <p className="quiet">
          Short explanations for people new to ripping.{" "}
          {hidden === 0 ? "None are hidden." : `${hidden} hidden.`}
        </p>
        {hidden > 0 && (
          <button
            type="button"
            onClick={() =>
              introductions.save(
                () => change({ hidden_introductions: [] }, () => api.saveIntroductions([])),
                "They will be shown again.",
              )
            }
          >
            Show hidden introductions again
          </button>
        )}
        <SaveNote {...introductions} />
      </section>
    </>
  );
}

function DriveOrder({
  drives,
  nameOf,
  onOrder,
}: {
  drives: Drive[];
  nameOf: (drive: Drive) => string;
  onOrder: (ids: string[], words: string) => void;
}) {
  const dragged = useRef<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  if (drives.length < 2) {
    return <p className="quiet">There is something to arrange once two drives are set up.</p>;
  }

  function move(id: string, to: number) {
    const drive = drives.find((d) => d.id === id);
    if (!drive || to < 0 || to >= drives.length || drives[to] === drive) return;
    const ids = drives.map((d) => d.id).filter((other) => other !== id);
    ids.splice(to, 0, id);
    onOrder(ids, `${nameOf(drive)} is now number ${to + 1} of ${drives.length}.`);
  }

  return (
    <>
      <p className="quiet">
        Match how they're stacked, or any order you like. You can also drag them. Drives that aren't
        set up come last.
      </p>
      <ol className="order">
        {drives.map((drive, n) => (
          // oxlint-disable-next-line jsx-a11y/no-noninteractive-element-interactions -- the buttons do the same
          <li
            key={drive.id}
            draggable
            className={over === drive.id ? "over" : undefined}
            onDragStart={(event) => {
              dragged.current = drive.id;
              event.dataTransfer.effectAllowed = "move";
            }}
            onDragOver={(event) => {
              event.preventDefault();
              setOver(drive.id);
            }}
            onDragEnd={() => setOver(null)}
            onDrop={(event) => {
              event.preventDefault();
              setOver(null);
              if (dragged.current) move(dragged.current, n);
            }}
          >
            <span className="number">{n + 1}</span>
            <span className="name">{nameOf(drive)}</span>
            {/* Not "disabled", which would take the focus away at the end of the list. */}
            <div className="actions">
              <button type="button" aria-disabled={n === 0} onClick={() => move(drive.id, n - 1)}>
                <Icon name="up" />
                <span>
                  Move up<span className="visually-hidden"> ({nameOf(drive)})</span>
                </span>
              </button>
              <button
                type="button"
                aria-disabled={n === drives.length - 1}
                onClick={() => move(drive.id, n + 1)}
              >
                <Icon name="down" />
                <span>
                  Move down<span className="visually-hidden"> ({nameOf(drive)})</span>
                </span>
              </button>
            </div>
          </li>
        ))}
      </ol>
    </>
  );
}

function AppearanceSettings({
  look,
  onAppearance,
}: {
  look: Appearance;
  onAppearance: (appearance: Appearance) => void;
}) {
  const { save, saved, problem } = useSaving();
  const onServer = useRef(look);

  function choose(change: Partial<Appearance>) {
    const next = { ...look, ...change };
    onAppearance(next);
    void save(async () => {
      try {
        await inOrder(() => api.saveAppearance(next));
        onServer.current = next;
      } catch (error) {
        onAppearance(onServer.current);
        throw error;
      }
    });
  }

  return (
    <section aria-labelledby="appearance">
      <h2 id="appearance">Appearance</h2>
      <p className="quiet">Used on every device that opens this gwhipper.</p>
      <Choices
        title="Theme"
        words={themeWords}
        value={look.theme}
        onChoose={(theme) => choose({ theme })}
      />
      <Choices
        title="Highlight color"
        hint="Marks drives that need you."
        words={highlightWords}
        value={look.highlight}
        onChoose={(highlight) => choose({ highlight })}
        swatches
      />
      <figure>
        <figcaption>Preview</figcaption>
        <div className="card needs-you">
          <p className="name">Example drive</p>
          <div className="card-body">
            <Disc state="not_audio" />
            <div className="card-text">
              <p className="main-words">Not an audio CD</p>
              <p>Swap it for an audio CD.</p>
            </div>
          </div>
        </div>
      </figure>
      <SaveNote saved={saved} problem={problem} />
    </section>
  );
}

function SignInSettings({ status }: { status: Status }) {
  const [changing, setChanging] = useState(false);
  return (
    <section aria-labelledby="sign-in">
      <h2 id="sign-in">Sign-in</h2>
      {status.login_disabled ? (
        <p className="quiet">
          Sign-in is turned off in your Docker configuration, so there is no password to change.
        </p>
      ) : (
        <>
          <p className="quiet">Each browser stays signed in for 90 days.</p>
          <button type="button" onClick={() => setChanging(true)}>
            Change password
          </button>
        </>
      )}
      {changing && (
        <PasswordDialog minPassword={status.min_password} onClose={() => setChanging(false)} />
      )}
    </section>
  );
}
