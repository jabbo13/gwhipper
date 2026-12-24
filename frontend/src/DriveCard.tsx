import type { ReactNode } from "react";
import type { Drive } from "./api";
import { Disc } from "./Disc";
import { DriveDetails } from "./DriveDialog";
import { Icon } from "./Icon";
import { retryWords } from "./RipDialogs";
import { useKeptFocus } from "./useKeptFocus";
import {
  actionWords,
  addWords,
  cardWords,
  discStatus,
  driveName,
  driveWhere,
  hasBegun,
  isAnalyzing,
  isDone,
  isWorking,
  missingNames,
  needsYou,
  shownTracks,
  suggested,
  trayWords,
} from "./words";

export type CardAction =
  | "settings"
  | "analyze"
  | "rip"
  | "have"
  | "options"
  | "release"
  | "find"
  | "details"
  | "look-up"
  | "eject"
  | "tracks"
  | "cancel"
  | "clear"
  | "retry"
  | "keep"
  | "delete";

type Button = [CardAction, string];

interface Buttons {
  main?: Button;
  also: Button[];
}

/** Whether its disc can be taken out: there is one, and nothing is using it. */
const canEject = (drive: Drive) =>
  ["disc_ready", "not_audio"].includes(drive.state) && !isWorking(drive);

/** What can be done now, besides ejecting: one main button at most, then the quieter ones. */
function cardButtons(drive: Drive): Buttons {
  const { rip, disc } = drive;
  const settings: Button = ["settings", actionWords(drive)];
  if (isAnalyzing(drive)) return { also: [] }; // its main words are the link
  const missing = rip && missingNames(rip);
  const add: Button | undefined = missing ? ["details", addWords[missing]] : undefined;
  if (rip?.state === "ripping") {
    const also: Button[] = [["tracks", "See rip progress"], ["cancel", "Cancel rip"]];
    return add ? { main: add, also } : { also };
  }
  if (rip && isDone(rip)) {
    const also: Button[] = [["tracks", "Show tracks"], ["clear", "Clear"]];
    return add && rip.state === "pending" ? { main: add, also } : { also };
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
  // Its details were already found or typed. whipper then refused it.
  if (disc.is_cdr && disc.wanted) {
    return { main: ["rip", "Rip anyway"], also: [options, settings] };
  }
  if (status === "check") {
    return { main: ["release", "Check release"], also: [settings] };
  }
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
    return { main: ["find", "Find release"], also: [["details", "Enter details"], settings] };
  }
  if (status === "offline") {
    return { main: ["look-up", "Look up again"], also: [["details", "Enter details"]] };
  }
  return { also: [settings] };
}

export const cardId = (drive: Drive) => `drive-${drive.id}`;

/** Shows that something is going on. The words next to it say what. */
function Dots() {
  return (
    <span className="dots" aria-hidden="true">
      <span>.</span>
      <span>.</span>
      <span>.</span>
    </span>
  );
}

export function DriveCard({
  drive,
  name,
  detailed,
  automatic,
  onAction,
}: {
  drive: Drive;
  name: string;
  detailed: boolean;
  automatic: boolean;
  onAction: (action: CardAction) => void;
}) {
  const card = useKeptFocus<HTMLElement>();
  const { rip, disc } = drive;
  const { main, album, artist, facts, say } = cardWords(drive, automatic);
  const tray = trayWords(drive);
  const { main: button, also } = cardButtons(drive);
  const ejects = canEject(drive);
  const ringShowsTracks = rip && !isAnalyzing(drive) && (rip.state !== "ripping" || hasBegun(rip));
  const look =
    drive.state === "cant_open" && !rip
      ? "problem"
      : needsYou(drive)
        ? "needs-you"
        : drive.state === "not_connected" && !rip
          ? "away"
          : isWorking(drive)
            ? "working"
            : rip?.state === "finished"
              ? "finished"
              : "";
  const only = disc && (disc.wanted ?? suggested(disc));
  const releaseId = rip ? rip.release_id : only?.id || null;
  const ready = !rip && !drive.needs_setup && drive.state === "disc_ready";
  const explain = ready && disc !== null && !disc.is_cdr && discStatus(disc) === "have";
  // A disc ID can be listed for the wrong release, or for only one of several.
  const changeable = ready && disc !== null && !disc.wanted && suggested(disc) !== undefined;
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
          tracks={ringShowsTracks ? shownTracks(rip) : undefined}
          releaseId={releaseId}
          group={rip ? rip.release_group : only?.group}
          icon={asking ? "question" : undefined}
          busy={isWorking(drive)}
          finished={look === "finished"}
        />
        <div className="card-text">
          <div className="card-state">
            <p className="main-words">
              {isAnalyzing(drive) ? press("analyze", main, "link") : main}
              {rip?.state === "ripping" && !hasBegun(rip) && <Dots />}
            </p>
            {explain && press("have", "Show folder", "link about")}
            {say && <p>{say}</p>}
            {tray && (
              <p className={drive.state === "tray_open" ? "tray-open" : undefined}>
                {drive.state === "tray_open" && <Icon name="trayOpen" />}
                <span>{tray}</span>
              </p>
            )}
            {album && (
              <div className="card-album">
                <p className="album">{album}</p>
                {artist && <p className="quiet one-line">{artist}</p>}
                {facts && <p className="quiet one-line">{facts}</p>}
                {changeable && press("release", "Choose another release", "link another")}
              </div>
            )}
          </div>
          {detailed && !rip && <DriveDetails drive={drive} inCard />}
          <div className="card-foot">
            {(button || ejects) && (
              <div className="main-row">
                {button && press(...button, "primary")}
                {ejects && (
                  <button
                    type="button"
                    className="eject"
                    title={button && "Eject"}
                    onClick={() => onAction("eject")}
                  >
                    <Icon name="eject" />
                    <span>
                      <span className={button && "visually-hidden"}>Eject</span>
                      <span className="visually-hidden"> for {name}</span>
                    </span>
                  </button>
                )}
              </div>
            )}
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
