import { type ReactNode, useEffect, useId, useRef } from "react";

/** The browser's own dialog. It keeps the focus inside, closes with Escape and
 * returns the focus afterwards. */
export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const home = opener?.closest("article")?.id;
    const element = dialog.current;
    element?.showModal();
    return () => {
      element?.close();
      // What opened it may be gone by now. Its card then takes the focus.
      if (opener?.isConnected) opener.focus();
      else if (home) document.getElementById(home)?.focus();
    };
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <h2 id={id}>{title}</h2>
      {children}
    </dialog>
  );
}
