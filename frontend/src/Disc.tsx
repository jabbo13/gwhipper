import type { DriveState, Track, TrackState } from "./api";
import { Cover } from "./Cover";
import { Icon, type IconName } from "./Icon";

const stateIcons: Partial<Record<DriveState, IconName>> = {
  tray_open: "eject",
  not_connected: "unplugged",
  cant_open: "locked",
  not_audio: "notMusic",
};
const SHINES: DriveState[] = ["disc_ready", "reading"];
/** Between two tracks, as a share of the whole ring. */
const GAP = 1.1;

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
  isOut = false,
  releaseId = null,
  icon: chosenIcon,
}: {
  state: DriveState;
  tracks?: Track[] | undefined;
  /** The rip has ended, and its disc isn't in the drive anymore. */
  isOut?: boolean;
  releaseId?: string | null;
  icon?: IconName | undefined;
}) {
  const icon = chosenIcon ?? (tracks && !isOut ? undefined : stateIcons[state]);
  const look = isOut ? `out disc-${state}` : tracks ? "ripped" : chosenIcon ? "asking" : state;
  return (
    <div className={`disc disc-${look}`} aria-hidden="true">
      <svg viewBox="0 0 120 120">
        {tracks ? (
          <Segments tracks={tracks} />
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
      {!icon && !isOut && <Cover key={releaseId} releaseId={releaseId} />}
      {icon && <Icon name={icon} />}
    </div>
  );
}

function Segments({ tracks }: { tracks: Track[] }) {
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
      className={`segment ${look}`}
      cx="60"
      cy="60"
      r="55"
      pathLength="100"
      strokeDasharray={`${length} 100`}
      strokeDashoffset={-start}
      transform="rotate(-90 60 60)"
    />
  ));
}
