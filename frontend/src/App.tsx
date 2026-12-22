import { useCallback, useEffect, useState } from "react";
import { api, type Status } from "./api";
import { Dashboard } from "./Dashboard";
import { SetupPage, SignInPage } from "./SignIn";
import { errorWords } from "./words";

export function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [problem, setProblem] = useState("");

  const refresh = useCallback(async () => {
    try {
      setStatus(await api.status());
      setProblem("");
    } catch (error) {
      setProblem(errorWords(error));
    }
  }, []);

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- it waits for the server first
    void refresh();
  }, [refresh]);

  if (problem && !status) {
    return (
      <main className="narrow">
        <h1>gwhipper</h1>
        <p role="alert">{problem}</p>
        <button type="button" onClick={refresh}>
          Try again
        </button>
      </main>
    );
  }
  if (!status) return <main className="narrow" aria-busy="true" />;
  if (status.setup_needed) {
    return <SetupPage minPassword={status.min_password} onDone={refresh} />;
  }
  if (!status.signed_in) return <SignInPage onDone={refresh} />;
  return <Dashboard status={status} onSignedOut={refresh} />;
}
