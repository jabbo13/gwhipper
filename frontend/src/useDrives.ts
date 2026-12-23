import { useEffect, useRef, useState } from "react";
import type { Drive, Rip } from "./api";
import { loadNewPage } from "./newPage";
import { nameAmong, spokenWords } from "./words";

interface Update {
  drives: Drive[];
  failed_rips: Rip[];
  pending_rips: Rip[];
}

/** What changed, in words, for people who can't see the page update. */
function describeChanges(before: Drive[], after: Drive[]): string {
  const old = new Map(before.map((d) => [d.id, d]));
  const now = new Set(after.map((d) => d.id));
  const news = after.flatMap((drive) => {
    const previous = old.get(drive.id);
    if (!previous) return [`${nameAmong(drive, after)}: new drive found.`];
    const words = spokenWords(drive);
    if (spokenWords(previous) === words) return [];
    return [`${nameAmong(drive, after)}: ${words}${words.endsWith("?") ? "" : "."}`];
  });
  const gone = before
    .filter((d) => !now.has(d.id))
    .map((d) => `${nameAmong(d, before)}: no longer listed.`);
  return [...news, ...gone].join(" ");
}

/** Follows the server's live updates. */
export function useDrives(onSignedOut: () => void) {
  const [update, setUpdate] = useState<Update | null>(null);
  const [connected, setConnected] = useState(true);
  const [announcement, setAnnouncement] = useState("");
  const latest = useRef<Drive[] | null>(null);

  useEffect(() => {
    let source: EventSource;
    let lost = false;
    let retry: ReturnType<typeof setTimeout>;

    function connect() {
      source = new EventSource("/api/events");
      source.addEventListener("open", () => {
        setConnected(true);
        // The server may have been updated in the meantime.
        if (lost) void loadNewPage();
        lost = false;
      });
      source.addEventListener("update", (event) => {
        const next: Update = JSON.parse(event.data);
        if (latest.current) {
          const news = describeChanges(latest.current, next.drives);
          if (news) setAnnouncement(news);
        }
        latest.current = next.drives;
        setUpdate(next);
      });
      source.addEventListener("signed-out", () => {
        source.close();
        onSignedOut();
      });
      source.addEventListener("error", () => {
        setConnected(false);
        lost = true;
        // The browser retries by itself, unless the server refused.
        if (source.readyState === EventSource.CLOSED) {
          onSignedOut();
          retry = setTimeout(connect, 5000);
        }
      });
    }

    connect();
    return () => {
      clearTimeout(retry);
      source.close();
    };
  }, [onSignedOut]);

  return {
    drives: update?.drives ?? null,
    failedRips: update?.failed_rips ?? null,
    pendingRips: update?.pending_rips ?? null,
    connected,
    announcement,
  };
}
