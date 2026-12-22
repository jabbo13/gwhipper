import { type FormEvent, type ReactNode, useState } from "react";
import { api } from "./api";
import { Disc } from "./Disc";
import { Field, PageHeading, useFocusOnError } from "./Field";
import { errorWords } from "./words";

interface SetupErrors {
  code?: string;
  password?: string;
  repeat?: string;
}

export function passwordErrors(password: string, repeat: string, min: number): SetupErrors {
  if (password.length < min) return { password: `Use at least ${min} characters.` };
  if (password !== repeat) return { repeat: "The two passwords don't match." };
  return {};
}

/** The frame around the pages for people who aren't signed in. */
export function Welcome({ children }: { children: ReactNode }) {
  return (
    <div className="welcome">
      <header>
        <span className="brand">gwhipper</span>
        <Disc state="disc_ready" />
      </header>
      <main>{children}</main>
    </div>
  );
}

export function SetupPage({ minPassword, onDone }: { minPassword: number; onDone: () => void }) {
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [errors, setErrors] = useState<SetupErrors>({});
  const [busy, setBusy] = useState(false);
  const form = useFocusOnError(errors);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found: SetupErrors = passwordErrors(password, repeat, minPassword);
    if (!code.trim()) found.code = "Enter the setup code.";
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await api.setUp(code, password);
      onDone();
    } catch (error) {
      setErrors({ code: errorWords(error, "That code isn't right. Check the log again.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Welcome>
      <PageHeading>Set up gwhipper</PageHeading>
      <p>
        Choose the password that you'll use to sign in. The setup code proves that this is your
        gwhipper, and not someone else's on your network.
      </p>
      <form ref={form} onSubmit={submit} noValidate>
        <Field
          label="Setup code"
          hint={
            <>
              It's in gwhipper's log. To see it, run <code>docker logs gwhipper</code>.
            </>
          }
          error={errors.code}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          required
        />
        <Field
          label="New password"
          hint={`At least ${minPassword} characters. A few unrelated words work well.`}
          error={errors.password}
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          required
        />
        <Field
          label="Repeat the password"
          error={errors.repeat}
          type="password"
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
          autoComplete="new-password"
          required
        />
        <button type="submit" className="primary" disabled={busy}>
          Finish setup
        </button>
      </form>
    </Welcome>
  );
}

export function SignInPage({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<{ text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useFocusOnError(error);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await api.signIn(password);
      onDone();
    } catch (failure) {
      setError({ text: errorWords(failure, "That password isn't right.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Welcome>
      <PageHeading>Sign in</PageHeading>
      <form ref={form} onSubmit={submit} noValidate>
        <Field
          label="Password"
          error={error?.text}
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          required
        />
        <button type="submit" className="primary" disabled={busy}>
          Sign in
        </button>
      </form>
      <details>
        <summary>Forgot your password?</summary>
        <p>Run these two commands on the computer where gwhipper is installed:</p>
        <pre>
          <code>{"docker exec gwhipper gwhipper forget-password\ndocker restart gwhipper"}</code>
        </pre>
        <p>
          gwhipper's log will then show a new setup code. Your drives and settings aren't affected.
        </p>
      </details>
    </Welcome>
  );
}

