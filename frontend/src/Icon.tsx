const paths = {
  drives: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 6.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5Z",
  // The gaps in its ring make it visible that it turns.
  ripping: "M12 3a9 9 0 0 1 9 9M12 21a9 9 0 0 1-9-9M12 7.5a4.5 4.5 0 0 1 4.5 4.5M12 16.5a4.5 4.5 0 0 1-4.5-4.5M12 11a1 1 0 1 0 0 2 1 1 0 0 0 0-2Z",
  settings: "M4 7h9m4 0h3M4 17h3m4 0h9M15 5a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM9 15a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z",
  signOut: "M14 4H6v16h8M10 12h10m-4-4 4 4-4 4",
  warning: "M12 4 2.8 20h18.4L12 4Zm0 6v4.5m0 2.7v.1",
  eject: "M12 6 5.5 13.5h13L12 6ZM5.5 18h13",
  // A drive with its tray out. Not the eject symbol, which looks like a button.
  trayOpen:
    "M3.5 4.5h17v5h-17zM6.5 9.5 4.5 19.5h15l-2-10M12 12c2.3 0 3.8.9 3.8 2.2s-1.5 2.2-3.8 2.2-3.8-.9-3.8-2.2S9.7 12 12 12Z",
  unplugged: "M9 3v4m6-4v4M7 7h10v4a5 5 0 0 1-10 0V7Zm5 9v5",
  locked: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
  question:
    "M9.2 9.2a2.9 2.9 0 1 1 4.1 2.7c-.9.5-1.3 1-1.3 2.1M12 17.3v.1M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z",
  info: "M12 11v5.5m0-9v.1M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z",
  failed: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm-3 6 6 6m0-6-6 6",
  pending: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 4v5l3 2",
  history: "M8.5 6H20M8.5 12H20M8.5 18H20M4 6h.1M4 12h.1M4 18h.1",
  close: "m6 6 12 12M18 6 6 18",
  done: "m5 13 4.5 4.5L19 7",
  play: "M8 5.5v13l10.5-6.5L8 5.5Z",
  pause: "M9 5.5v13m6-13v13",
  up: "M12 19V5m-6 6 6-6 6 6",
  down: "M12 5v14m-6-6 6 6 6-6",
  notMusic: "M9.5 17V6.5l8-2V15M7.5 15a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM15.5 13a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM4 4l16 16",
};

export type IconName = keyof typeof paths;

/** Decoration only. The words next to it carry the meaning. */
export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={paths[name]} />
    </svg>
  );
}
