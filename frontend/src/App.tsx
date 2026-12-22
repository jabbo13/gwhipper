import { useCallback, useEffect, useState } from "react";
import { api, type Appearance, type Status } from "./api";
import { showAppearance } from "./appearance";
import { Shell } from "./Shell";
import { SetupPage, SignInPage, Welcome } from "./SignIn";
import { errorWords } from "./words";

export function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [problem, setProblem] = useState("");

  const refresh = useCallback(async () => {
    try {
      const next = await api.status();
      showAppearance(next.appearance);
      setStatus(next);
      setProblem("");
    } catch (error) {
      setProblem(errorWords(error));
    }
  }, []);

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- it waits for the server first
    void refresh();
  }, [refresh]);

  const changeAppearance = useCallback((appearance: Appearance) => {
    showAppearance(appearance);
    setStatus((now) => now && { ...now, appearance });
  }, []);

  if (problem && !status) {
    return (
      <Welcome>
        <h1>Can't connect</h1>
        <p role="alert">{problem}</p>
        <button type="button" onClick={refresh}>
          Try again
        </button>
      </Welcome>
    );
  }
  if (!status) return <main aria-busy="true" />;
  if (status.setup_needed) {
    return <SetupPage minPassword={status.min_password} onDone={refresh} />;
  }
  if (!status.signed_in) return <SignInPage onDone={refresh} />;
  return <Shell status={status} onAppearance={changeAppearance} onSignedOut={refresh} />;
}
