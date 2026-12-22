import type { DriveState } from "./api";
import { Icon, type IconName } from "./Icon";

const stateIcons: Partial<Record<DriveState, IconName>> = {
  tray_open: "eject",
  not_connected: "unplugged",
  cant_open: "locked",
  not_audio: "notMusic",
};
const SHINES: DriveState[] = ["disc_ready", "reading"];

/** A drive, drawn as a disc inside a ring. Decoration only: its status is also in words. */
export function Disc({ state }: { state: DriveState }) {
  const icon = stateIcons[state];
  return (
    <div className={`disc disc-${state}`} aria-hidden="true">
      <svg viewBox="0 0 120 120">
        <circle className="ring" cx="60" cy="60" r="55" pathLength="100" />
        <circle className="face" cx="60" cy="60" r="46" />
        {SHINES.includes(state) && (
          <path
            className="shine"
            d="M60 60 28.1 26.9A46 46 0 0 1 51.2 14.8ZM60 60l31.9 33.1a46 46 0 0 1-23.1 12.1Z"
          />
        )}
        {!icon && <circle className="hub" cx="60" cy="60" r="9" />}
      </svg>
      {icon && <Icon name={icon} />}
    </div>
  );
}
