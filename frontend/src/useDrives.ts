import { useEffect, useRef, useState } from "react";
import type { Drive } from "./api";
import { nameAmong, stateWords } from "./words";

/** What changed, in words, for people who can't see the page update. */
function describeChanges(before: Drive[], after: Drive[]): string {
  const old = new Map(before.map((d) => [d.id, d]));
  const now = new Set(after.map((d) => d.id));
  const news = after.flatMap((drive) => {
    const previous = old.get(drive.id);
    if (!previous) return [`${nameAmong(drive, after)}: new drive found.`];
    if (previous.state === drive.state) return [];
    return [`${nameAmong(drive, after)}: ${stateWords[drive.state]}.`];
  });
  const gone = before
    .filter((d) => !now.has(d.id))
    .map((d) => `${nameAmong(d, before)}: no longer listed.`);
  return [...news, ...gone].join(" ");
}

/** Follows the server's live updates. */
export function useDrives(onSignedOut: () => void) {
  const [drives, setDrives] = useState<Drive[] | null>(null);
  const [connected, setConnected] = useState(true);
  const [announcement, setAnnouncement] = useState("");
  const latest = useRef<Drive[] | null>(null);

  useEffect(() => {
    let source: EventSource;
    let retry: ReturnType<typeof setTimeout>;

    function connect() {
      source = new EventSource("/api/events");
      source.addEventListener("open", () => setConnected(true));
      source.addEventListener("drives", (event) => {
        const next: Drive[] = JSON.parse(event.data);
        if (latest.current) {
          const news = describeChanges(latest.current, next);
          if (news) setAnnouncement(news);
        }
        latest.current = next;
        setDrives(next);
      });
      source.addEventListener("signed-out", () => {
        source.close();
        onSignedOut();
      });
      source.addEventListener("error", () => {
        setConnected(false);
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

  return { drives, connected, announcement };
}
