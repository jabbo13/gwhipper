/** What whipper printed, as plain text that can be copied. */

import { type ReactNode, useEffect, useRef, useState } from "react";
import { api, type Rip } from "./api";
import { errorWords } from "./words";

const REFRESH_MS = 1000;

export function OutputText({
  name,
  copyWords,
  follow = false,
  children,
}: {
  name: string;
  copyWords: string;
  /** Keep showing the newest line, unless someone has scrolled up to read. */
  follow?: boolean;
  children: string;
}) {
  const text = useRef<HTMLPreElement>(null);
  const atEnd = useRef(true);
  const [said, setSaid] = useState("");
  useEffect(() => {
    const box = text.current;
    if (follow && children && box && atEnd.current) box.scrollTop = box.scrollHeight;
  }, [follow, children]);

  function noticePlace() {
    const box = text.current;
    if (box) atEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < 8;
  }

  async function copy() {
    setSaid("");
    const copied = await copyText(children, text.current);
    setSaid(copied ? "Copied." : "The browser didn't allow that. Select the text to copy it.");
  }
  return (
    <>
      {/* oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- it scrolls, so the keyboard must reach it */}
      <pre ref={text} tabIndex={0} role="region" aria-label={name} onScroll={noticePlace}>
        {children}
      </pre>
      <div className="actions">
        <button type="button" onClick={copy}>
          {copyWords}
        </button>
        <span role="status">{said}</span>
      </div>
    </>
  );
}

/** whipper's output during a rip, folded away at first. It isn't announced: it changes too often. */
export function LiveOutput({ rip }: { rip: Rip }) {
  const [open, setOpen] = useState(false);
  const [output, setOutput] = useState({ lines: [] as string[], now: "" });
  const [problem, setProblem] = useState("");
  const ripping = rip.state === "ripping";
  const section = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    if (open) section.current?.scrollIntoView({ block: "nearest" });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    let closed = false;
    let timer: number | undefined;
    async function refresh() {
      try {
        const latest = await api.ripOutput(rip.id);
        if (closed) return;
        setOutput(latest);
        setProblem("");
      } catch (error) {
        if (closed) return;
        setProblem(errorWords(error));
      }
      if (ripping) timer = window.setTimeout(refresh, REFRESH_MS);
    }
    void refresh();
    return () => {
      closed = true;
      window.clearTimeout(timer);
    };
  }, [open, ripping, rip.id]);

  let last: ReactNode = output.now;
  if (problem) last = problem;
  else if (!ripping) last = "whipper is done.";
  return (
    <details
      ref={section}
      className="log"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>whipper's output</summary>
      {open && (
        <>
          <p className="output-now">{last}</p>
          <OutputText name="whipper's output" copyWords="Copy the output" follow>
            {output.lines.join("\n")}
          </OutputText>
        </>
      )}
    </details>
  );
}

async function copyText(content: string, shown: HTMLElement | null): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(content);
    return true;
  } catch {
    // Browsers only offer that on https addresses, and many people have none at home.
    const selection = getSelection();
    if (!shown || !selection) return false;
    selection.selectAllChildren(shown);
    const copied = document.execCommand("copy");
    if (copied) selection.removeAllRanges();
    return copied;
  }
}
