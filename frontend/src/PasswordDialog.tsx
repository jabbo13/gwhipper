import { type FormEvent, useState } from "react";
import { api } from "./api";
import { Dialog } from "./Dialog";
import { Field, useFocusOnError } from "./Field";
import { passwordErrors } from "./SignIn";
import { errorWords } from "./words";

export function PasswordDialog({
  minPassword,
  onClose,
}: {
  minPassword: number;
  onClose: () => void;
}) {
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [errors, setErrors] = useState<{ current?: string; password?: string; repeat?: string }>(
    {},
  );
  const [busy, setBusy] = useState(false);
  const form = useFocusOnError(errors);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = passwordErrors(password, repeat, minPassword);
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await api.changePassword(current, password);
      onClose();
    } catch (error) {
      setErrors({ current: errorWords(error, "That isn't your current password.") });
      setBusy(false);
    }
  }

  return (
    <Dialog title="Change password" onClose={onClose}>
      <p>This signs you out on every other device.</p>
      <form ref={form} onSubmit={submit} noValidate>
        <Field
          label="Current password"
          type="password"
          error={errors.current}
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          autoComplete="current-password"
          required
        />
        <Field
          label="New password"
          hint={`At least ${minPassword} characters.`}
          type="password"
          error={errors.password}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          required
        />
        <Field
          label="Repeat the new password"
          type="password"
          error={errors.repeat}
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
          autoComplete="new-password"
          required
        />
        <div className="actions">
          <button type="submit" className="primary" disabled={busy}>
            Change password
          </button>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Dialog>
  );
}
