import { type ReactNode, useEffect, useId, useRef } from "react";
import { Icon } from "./Icon";

/** The browser's own dialog. It keeps the focus inside, closes with Escape and
 * returns the focus afterwards. The dismiss icon does the same as Escape and the button that
 * closes the window: it never stops a rip or an analysis. */
export function Dialog({
  title,
  wide = false,
  onClose,
  children,
}: {
  title: string;
  /** For tables, which need the room. */
  wide?: boolean;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const top = useRef<HTMLDivElement>(null);
  const id = useId();

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const home = opener?.closest("article")?.id;
    const element = dialog.current;
    // The browser focuses the first control. That should be one of the window's own, not the
    // way out. A table can be long, and its first control far down, so there the icon is right.
    if (top.current) top.current.inert = !element?.classList.contains("wide");
    element?.showModal();
    if (top.current) top.current.inert = false;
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
      <div className="dialog-top" ref={top}>
        <h2 id={id}>{title}</h2>
        <button type="button" className="dismiss" title="Close" onClick={onClose}>
          <Icon name="close" />
          <span className="visually-hidden">Close this window</span>
        </button>
      </div>
      <div className="dialog-rest">{children}</div>
    </dialog>
  );
}
