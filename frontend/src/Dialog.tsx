import { type ReactNode, useEffect, useId, useRef } from "react";
import { Icon } from "./Icon";

/** The browser's own dialog. It keeps the focus inside, closes with Escape and
 * returns the focus afterwards. */
export function Dialog({
  title,
  wide = false,
  onClose,
  children,
}: {
  title: string;
  /** For tables, which need the room. They can be long, so there is a way out at the top, too. */
  wide?: boolean;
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
      className={wide ? "wide" : undefined}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      {wide ? (
        <div className="dialog-top">
          <h2 id={id}>{title}</h2>
          <button type="button" className="dismiss" title="Close" onClick={onClose}>
            <Icon name="close" />
            <span className="visually-hidden">Close this window</span>
          </button>
        </div>
      ) : (
        <h2 id={id}>{title}</h2>
      )}
      {wide ? <div className="dialog-rest">{children}</div> : children}
    </dialog>
  );
}
