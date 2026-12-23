import type { DriveState, Track, TrackState } from "./api";
import { Cover } from "./Cover";
import { Icon, type IconName } from "./Icon";

const stateIcons: Partial<Record<DriveState, IconName>> = {
  tray_open: "trayOpen",
  not_connected: "unplugged",
  cant_open: "locked",
  not_audio: "notMusic",
};
const SHINES: DriveState[] = ["disc_ready", "reading"];
/** Between two tracks, as a share of the whole ring. */
const GAP = 1.1;
/** Parts of the ring while the number of tracks isn't known, and seconds for a wave to go round. */
const WAVE_PARTS = 12;
const WAVE_SECONDS = 1.8;

const segmentLooks: Record<TrackState, string> = {
  waiting: "",
  ripping: "now",
  ripped: "done",
  failed: "failed",
  accurate: "done",
  no_match: "done",
  not_in_database: "done",
};

/** A drive, drawn as a disc inside a ring. During a rip, the ring has a part for each
 * track. Decoration only: its status is also in words. */
export function Disc({
  state,
  tracks,
  releaseId = null,
  icon: chosenIcon,
  busy = false,
  finished = false,
}: {
  state: DriveState;
  tracks?: Track[] | undefined;
  releaseId?: string | null;
  icon?: IconName | undefined;
  /** Whether something is being done with the disc. A wave then goes round the ring, or
   * round the tracks that are done, and the current track pulses. */
  busy?: boolean;
  /** Whether a rip has just ended well. */
  finished?: boolean;
}) {
  const icon = chosenIcon ?? (tracks ? undefined : stateIcons[state]);
  const look = tracks ? "ripped" : chosenIcon ? "asking" : state;
  return (
    <div className={`disc disc-${look}`} aria-hidden="true">
      <svg viewBox="0 0 120 120">
        {tracks ? (
          // All of them start over when a track is done, so that they stay in step.
          <Segments key={tracks.filter((t) => t.state === "ripped").length} tracks={tracks} busy={busy} />
        ) : busy ? (
          <Wave />
        ) : (
          <circle className="ring" cx="60" cy="60" r="55" pathLength="100" />
        )}
        <circle className="face" cx="60" cy="60" r="46" />
        {!icon && SHINES.includes(state) && (
          <path
            className="shine"
            d="M60 60 28.1 26.9A46 46 0 0 1 51.2 14.8ZM60 60l31.9 33.1a46 46 0 0 1-23.1 12.1Z"
          />
        )}
        {!icon && <circle className="hub" cx="60" cy="60" r="9" />}
      </svg>
      {!icon && <Cover key={releaseId} releaseId={releaseId} />}
      {icon && <Icon name={icon} />}
      {finished && (
        <span className="badge">
          <Icon name="done" />
        </span>
      )}
    </div>
  );
}

function Wave() {
  return Array.from({ length: WAVE_PARTS }, (_, n) => (
    <circle
      key={n}
      className="wave"
      cx="60"
      cy="60"
      r="55"
      pathLength="100"
      strokeDasharray={`${100 / WAVE_PARTS - GAP} 100`}
      strokeDashoffset={(-100 * n) / WAVE_PARTS}
      transform="rotate(-90 60 60)"
      // Negative, so that the wave is complete from the start.
      style={{ animationDelay: `${(n / WAVE_PARTS - 1) * WAVE_SECONDS}s` }}
    />
  ));
}

function Segments({ tracks, busy }: { tracks: Track[]; busy: boolean }) {
  const total = tracks.reduce((sum, track) => sum + track.seconds, 0) || 1;
  const parts = tracks.map((track, n) => {
    const before = tracks.slice(0, n).reduce((sum, t) => sum + t.seconds, 0);
    return {
      number: track.number,
      look: segmentLooks[track.state],
      start: (100 * before) / total,
      length: Math.max((100 * track.seconds) / total - GAP, 0.4),
    };
  });
  return parts.map(({ number, look, start, length }) => (
    <circle
      key={number}
      className={`segment ${look} ${busy ? "busy" : ""}`}
      cx="60"
      cy="60"
      r="55"
      pathLength="100"
      strokeDasharray={`${length} 100`}
      strokeDashoffset={-start}
      transform="rotate(-90 60 60)"
      style={busy && look === "done" ? { animationDelay: `${(start / 100 - 1) * WAVE_SECONDS}s` } : undefined}
    />
  ));
}
