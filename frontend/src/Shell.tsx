import { type ReactNode, useState } from "react";
import { api, type Appearance, type Status } from "./api";
import { Dashboard } from "./Dashboard";
import { Icon, type IconName } from "./Icon";
import { type Route, useRoute } from "./route";
import { SettingsPage } from "./SettingsPage";
import { useDrives } from "./useDrives";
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
  const { drives, connected, announcement } = useDrives(onSignedOut);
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
    <div className="shell">
      <header className="rail">
        <div className="rail-inside">
        <span className="brand">gwhipper</span>
        <nav aria-label="Main">
          <NavLink to="drives" current={route} icon="drives">
            Drives
          </NavLink>
          <NavLink to="settings" current={route} icon="settings">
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
        {status.login_disabled && (
          <section aria-label="Security warning" className="notice">
            <Icon name="warning" />
            <p>
              <strong>Sign-in is turned off.</strong> Anyone on your network can use gwhipper and
              change its settings.
            </p>
          </section>
        )}
        {problem && (
          <p role="alert" className="error">
            {problem}
          </p>
        )}
        {route === "settings" ? (
          <SettingsPage status={status} onAppearance={onAppearance} />
        ) : (
          <Dashboard drives={drives} connected={connected} simulated={status.simulated} />
        )}
      </main>
      <div className="visually-hidden" role="status" data-testid="announcements">
        {announcement}
      </div>
    </div>
  );
}

function NavLink({
  to,
  current,
  icon,
  children,
}: {
  to: Route;
  current: Route;
  icon: IconName;
  children: ReactNode;
}) {
  return (
    <a className="rail-item" href={`#/${to}`} aria-current={to === current ? "page" : undefined}>
      <Icon name={icon} />
      {children}
    </a>
  );
}
