import { useId, useState } from "react";
import { api, type Drive, type SimulatedAction } from "./api";
import { driveName, driveWhere } from "./words";

const actions: [SimulatedAction, string][] = [
  ["one_match", "Insert a CD with one match"],
  ["several", "Insert a CD with several matches"],
  ["same_barcode", "Insert a CD with several matches, one with its barcode"],
  ["other_barcode", "Insert a CD with a different barcode than its match"],
  ["other_releases", "Insert a CD whose album has other releases"],
  ["unknown", "Insert a CD with no match"],
  ["cdr", "Insert a CD-R"],
  ["scratched", "Insert a scratched CD"],
  ["offline", "Insert a CD while MusicBrainz is unreachable"],
  ["insert-again", "Insert the last CD again"],
  ["add-to-musicbrainz", "Pretend that the CD was added to MusicBrainz"],
  ["insert-data", "Insert a data disc"],
  ["open", "Open the tray"],
  ["close", "Close the empty tray"],
  ["unplug", "Unplug"],
];

/** Works the simulated drives. Real drives never show this. */
export function Demo({ drives }: { drives: Drive[] }) {
  const id = useId();
  const [chosen, setChosen] = useState("");
  const here = drives.filter((d) => d.serial && d.state !== "not_connected");
  const serial = here.find((d) => d.serial === chosen)?.serial ?? here[0]?.serial;
  return (
    <section className="demo" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>Demo mode</h2>
      <p>These drives are simulated. No real drive is being used.</p>
      {serial && (
        <>
          <div className="field">
            <label htmlFor={id}>Drive to try things with</label>
            <select id={id} value={serial} onChange={(e) => setChosen(e.target.value)}>
              {here.map((drive) => (
                <option key={drive.id} value={drive.serial ?? ""}>
                  {driveName(drive)} ({driveWhere(drive)})
                </option>
              ))}
            </select>
          </div>
          <div className="actions">
            {actions.map(([action, label]) => (
              <button key={action} type="button" onClick={() => api.simulate(serial, action)}>
                {label}
              </button>
            ))}
          </div>
        </>
      )}
      <button
        type="button"
        onClick={() =>
          Promise.allSettled(
            Array.from({ length: 16 }, (_, n) =>
              api.simulate(`SIM${String(n).padStart(4, "0")}`, "plug"),
            ),
          )
        }
      >
        Plug in every simulated drive
      </button>
    </section>
  );
}
