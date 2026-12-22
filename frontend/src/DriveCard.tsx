import { type ReactNode, useEffect, useRef } from "react";
import type { Drive } from "./api";
import { Disc } from "./Disc";
import { DriveDetails } from "./DriveDialog";
import { Icon } from "./Icon";
import { retryWords } from "./RipDialogs";
import {
  actionWords,
  cardWords,
  discStatus,
  driveName,
  driveWhere,
  isWorking,
  needsYou,
  shownTracks,
  trayWords,
} from "./words";

export type CardAction =
  | "settings"
  | "rip"
  | "have"
  | "options"
  | "release"
  | "unknown"
  | "look-up"
  | "tracks"
  | "cancel"
  | "clear"
  | "retry"
  | "keep"
  | "delete";

type Button = [CardAction, string];

/** What can be done now: one main button at most, then the quieter ones. */
function cardButtons(drive: Drive): { main?: Button; also: Button[] } {
  const { rip, disc } = drive;
  const settings: Button = ["settings", actionWords(drive)];
  if (rip?.state === "ripping") {
    return { also: [["tracks", "Show tracks"], ["cancel", "Cancel rip"]] };
  }
  if (rip?.state === "finished") {
    return { also: [["tracks", "Show tracks"], ["clear", "Clear"]] };
  }
  if (rip) {
    const also: Button[] = [["delete", "Delete"]];
    if (rip.has_files) also.unshift(["keep", "Keep it anyway"]);
    return rip.disc_in ? { main: ["retry", retryWords(rip)], also } : { also };
  }
  const gone = drive.state === "cant_open" || drive.state === "not_connected";
  if (drive.needs_setup && !gone) return { main: settings, also: [] };
  if (drive.state !== "disc_ready" || !disc) return { also: [settings] };

  const status = discStatus(disc);
  const options: Button = ["options", "Rip options"];
  if (status === "several") {
    return { main: ["release", disc.is_cdr ? "Rip anyway" : "Choose release"], also: [settings] };
  }
  if (status === "have") {
    return { main: ["rip", "Rip anyway"], also: [options, settings] };
  }
  if (status === "ready") {
    return { main: ["rip", disc.is_cdr ? "Rip anyway" : "Rip"], also: [options, settings] };
  }
  if (status === "none") {
    const main: Button = ["unknown", disc.is_cdr ? "Rip anyway" : "Rip as unknown disc"];
    return { main, also: [options, settings] };
  }
  if (status === "offline") {
    return { main: ["look-up", "Look up again"], also: [["unknown", "Rip as unknown disc"]] };
  }
  return { also: [settings] };
}

export const cardId = (drive: Drive) => `drive-${drive.id}`;

export function DriveCard({
  drive,
  name,
  detailed,
  onAction,
}: {
  drive: Drive;
  name: string;
  detailed: boolean;
  onAction: (action: CardAction) => void;
}) {
  const card = useKeptFocus();
  const { rip, disc } = drive;
  const { main, album, artist, say } = cardWords(drive);
  const tray = trayWords(drive);
  const { main: button, also } = cardButtons(drive);
  const look =
    drive.state === "cant_open" && !rip
      ? "problem"
      : needsYou(drive)
        ? "needs-you"
        : drive.state === "not_connected" && !rip
          ? "away"
          : isWorking(drive)
            ? "working"
            : "";
  const releaseId = rip ? rip.release_id : (disc?.releases.length === 1 && disc.releases[0]?.id) || null;
  const ready = !rip && !drive.needs_setup && drive.state === "disc_ready";
  const explain = ready && disc !== null && !disc.is_cdr && discStatus(disc) === "have";
  const asking = !rip && !drive.needs_setup && disc !== null && needsYou(drive);
  const press = (action: CardAction, words: ReactNode, className?: string, icon?: boolean) => (
    <button key={action} type="button" className={className} onClick={() => onAction(action)}>
      {icon && <Icon name="settings" />}
      <span>
        {words}
        <span className="visually-hidden"> for {name}</span>
      </span>
    </button>
  );
  return (
    <article
      ref={card}
      id={cardId(drive)}
      className={`card ${look}`}
      aria-label={name}
      tabIndex={-1}
    >
      <header className="card-head">
        <h2>{driveName(drive)}</h2>
        <p className="quiet where one-line">{driveWhere(drive)}</p>
      </header>
      <div className="card-body">
        <Disc
          state={drive.state}
          tracks={rip ? shownTracks(rip) : undefined}
          releaseId={releaseId}
          icon={asking ? "question" : undefined}
        />
        <div className="card-text">
          <div className="card-state">
            <p className="main-words">{main}</p>
            {explain && press("have", "Show folder", "link about")}
            {album && <p className="album">{album}</p>}
            {artist && <p className="quiet one-line">{artist}</p>}
            {say && <p>{say}</p>}
            {tray && (
              <p className={drive.state === "tray_open" ? "tray-open" : undefined}>
                {drive.state === "tray_open" && <Icon name="eject" />}
                <span>{tray}</span>
              </p>
            )}
          </div>
          {detailed && !rip && <DriveDetails drive={drive} inCard />}
          <div className="card-foot">
            {button && press(...button, "primary")}
            {also.length > 0 && (
              <div className="pair">
                {also.map(([action, words]) =>
                  press(action, words, "calm", also.length === 1 && action === "settings"),
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </article>
  );
}

/** When a pressed button disappears, its card takes the focus instead of nothing. */
function useKeptFocus() {
  const card = useRef<HTMLElement>(null);
  const inside = useRef(false);
  useEffect(() => {
    const element = card.current;
    if (!element) return;
    const came = () => (inside.current = true);
    const left = (event: FocusEvent) => {
      const from = event.target as Node;
      // A button that was removed is no longer on the page a moment later.
      queueMicrotask(() => {
        if (from.isConnected) inside.current = element.contains(document.activeElement);
      });
    };
    element.addEventListener("focusin", came);
    element.addEventListener("focusout", left);
    return () => {
      element.removeEventListener("focusin", came);
      element.removeEventListener("focusout", left);
    };
  }, []);
  useEffect(() => {
    if (inside.current && document.activeElement === document.body) card.current?.focus();
  });
  return card;
}
