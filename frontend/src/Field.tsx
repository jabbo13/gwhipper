import { type InputHTMLAttributes, type ReactNode, useEffect, useId, useRef } from "react";
import { Icon } from "./Icon";

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: ReactNode;
  error?: string;
}

/** A text box with its label, hint and error tied together for screen readers. */
export function Field({ label, hint, error, ...input }: FieldProps) {
  const id = useId();
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint && (
        <div className="hint" id={`${id}-hint`}>
          {hint}
        </div>
      )}
      <input
        id={id}
        aria-describedby={described || undefined}
        aria-invalid={error ? true : undefined}
        {...input}
      />
      {error && (
        <div className="error" id={`${id}-error`}>
          <Icon name="warning" />
          <span>{error}</span>
        </div>
      )}
    </div>
  );
}

/** A page's main heading. It takes the focus, so screen readers read it out. */
export function PageHeading({ children, hidden }: { children: string; hidden?: boolean }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    document.title = `${children} - gwhipper`;
    heading.current?.focus();
  }, [children]);
  return (
    <h1 ref={heading} tabIndex={-1} className={hidden ? "visually-hidden" : undefined}>
      {children}
    </h1>
  );
}

/** Moves to the first box with a problem, once the page shows the problems. */
export function useFocusOnError<T extends HTMLElement = HTMLFormElement>(errors: unknown) {
  const form = useRef<T>(null);
  useEffect(() => {
    form.current
      ?.querySelector<HTMLElement>('input[aria-invalid="true"], [aria-invalid="true"] input')
      ?.focus();
    // oxlint-disable-next-line react/exhaustive-effect-dependencies -- run after each attempt
  }, [errors]);
  return form;
}
