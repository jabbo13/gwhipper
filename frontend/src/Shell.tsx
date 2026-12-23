import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { api, type Appearance, type Drive, type Rip, type Settings, type Status } from "./api";
import { Dashboard } from "./Dashboard";
import { FailedRips } from "./FailedRips";
import { HistoryPage } from "./HistoryPage";
import { Icon, type IconName } from "./Icon";
import { PendingRips } from "./PendingRips";
import { useRoute } from "./route";
import { SettingsPage } from "./SettingsPage";
import { useDrives } from "./useDrives";
import { readSettings, saveSettings, SettingsContext, type SettingsStore } from "./useSettings";
import { errorWords } from "./words";

/** Everything around a page once someone is signed in. */
export function Shell({
  status,
  onAppearance,
  onSignedOut,
}: {
  status: Status;
  onAppearance: (appearance: Appearance) => void;
  onSignedOut: () => void;
}) {
  const route = useRoute();
  const { drives, failedRips, pendingRips, connected, announcement } = useDrives(onSignedOut);
  // Seen from every page. Without a connection, nobody knows.
  const ripping = connected && drives?.some((drive) => drive.rip?.state === "ripping");
  const [problem, setProblem] = useState("");
  const [settings, setSettings] = useState<Settings | null>(null);
  const reload = useCallback(async () => setSettings(await readSettings()), []);

  useEffect(() => {
    let retry: ReturnType<typeof setTimeout>;
    const load = () =>
      reload().catch(() => {
        retry = setTimeout(load, 3000);
      });
    void load();
    return () => clearTimeout(retry);
  }, [reload]);

  const store = useMemo<SettingsStore | null>(
    () =>
      settings && {
        settings,
        reload,
        change: async (next, save) => {
          setSettings((now) => now && { ...now, ...next });
          try {
            await saveSettings(save);
          } catch (error) {
            await reload().catch(() => setSettings(settings));
            throw error;
          }
        },
      },
    [settings, reload],
  );

  async function signOut() {
    try {
      await api.signOut();
      onSignedOut();
    } catch (error) {
      setProblem(errorWords(error));
    }
  }

  return (
    <div className="shell">
      <header className="rail">
        <div className="rail-inside">
        <span className="brand">
          gwhipper
          <img src="/icon.svg" alt="" />
        </span>
        <nav aria-label="Main">
          <NavLink to="drives" current={route.page} icon={ripping ? "ripping" : "drives"}>
            <span>
              Drives{ripping && <span className="visually-hidden"> (ripping)</span>}
            </span>
          </NavLink>
          <NavLink to="failed" current={route.page} icon="failed">
            Failed rips
          </NavLink>
          <NavLink to="pending" current={route.page} icon="pending">
            Pending
          </NavLink>
          <NavLink to="history" current={route.page} icon="history">
            History
          </NavLink>
          <NavLink to="settings" current={route.page} icon="settings">
            Settings
          </NavLink>
        </nav>
        {!status.login_disabled && (
          <button type="button" className="rail-item" onClick={signOut}>
            <Icon name="signOut" />
            Sign out
          </button>
        )}
        </div>
      </header>
      <main>
        {problem && (
          <p role="alert" className="error">
            {problem}
          </p>
        )}
        {store && (
          <SettingsContext value={store}>
            {route.page === "settings" ? (
              <SettingsPage
                section={route.section}
                status={status}
                drives={drives}
                onAppearance={onAppearance}
              />
            ) : route.page === "failed" ? (
              <FailedRips rips={failedRips} drives={drives} />
            ) : route.page === "pending" ? (
              <PendingRips rips={pendingRips} />
            ) : route.page === "history" ? (
              <HistoryPage news={endedRips(drives, failedRips, pendingRips)} />
            ) : (
              <Dashboard drives={drives} connected={connected} simulated={status.simulated} />
            )}
          </SettingsContext>
        )}
      </main>
      <div className="visually-hidden" role="status" data-testid="announcements">
        {announcement}
      </div>
    </div>
  );
}

/** Changes when a rip ends or is decided, so that the history knows. */
const endedRips = (drives: Drive[] | null, ...lists: (Rip[] | null)[]) =>
  JSON.stringify([drives?.map((d) => d.rip && [d.rip.id, d.rip.state]), lists.map((l) => l?.map((r) => r.id))]);

function NavLink({
  to,
  current,
  icon,
  children,
}: {
  to: string;
  current: string;
  icon: IconName;
  children: ReactNode;
}) {
  return (
    <a className={`rail-item icon-${icon}`} href={`#/${to}`} aria-current={to === current ? "page" : undefined}>
      <Icon name={icon} />
      {children}
    </a>
  );
}
