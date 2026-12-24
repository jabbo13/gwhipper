import { useState } from "react";
import { api, type Rip } from "./api";
import { Cover } from "./Cover";
import { PageHeading } from "./Field";
import { Icon } from "./Icon";
import { ConfirmDialog, DeleteDialog, TracksDialog } from "./RipDialogs";
import { DetailsDialog } from "./UnrecognizedDialogs";
import { useKeptFocus } from "./useKeptFocus";
import { addWords, dayWords, enteredWords, isWhole, missingNames, outcomeWords } from "./words";

type Action = "details" | "tracks" | "move" | "delete";

/** Finished rips that can't go to the library yet, because they lack names. */
export function PendingRips({ rips }: { rips: Rip[] | null }) {
  const [open, setOpen] = useState<{ action: Action; rip: Rip } | null>(null);
  const [news, setNews] = useState("");
  const close = () => setOpen(null);
  const page = useKeptFocus<HTMLDivElement>("h1");
  // Titles that were added elsewhere in the meantime are shown, too.
  const rip = open && (rips?.find((each) => each.id === open.rip.id) ?? open.rip);
  const moved = (title: string) => setNews(`${title} is now in your library.`);

  const button = (action: Action, each: Rip, words: string, className?: string) => (
    <button
      type="button"
      className={className}
      onClick={() => {
        setNews("");
        setOpen({ action, rip: each });
      }}
    >
      {words}
      <span className="visually-hidden"> ({each.title})</span>
    </button>
  );
  return (
    <div className="failed-rips pending" ref={page}>
      <PageHeading>Pending</PageHeading>
      {rips?.length === 0 ? (
        <p>None right now. Finished rips that still need track titles are listed here.</p>
      ) : (
        <p>
          Rips that finished, but still need track titles. Once an album has all of them, gwhipper
          names the files and moves it to your library.
        </p>
      )}
      <div role="status">{news && <p className="news">{news}</p>}</div>
      {rips && rips.length > 0 && (
        <ul className="set-aside">
          {rips.map((each) => {
            const missing = missingNames(each);
            return (
              <li key={each.id}>
                <div className="sleeve">
                  <Icon name="drives" />
                  <Cover releaseId={each.release_id} group={each.release_group} />
                </div>
                <div>
                  <h2>{each.title}</h2>
                  {each.artist && <p className="quiet">{each.artist}</p>}
                  <p className="why">{enteredWords(each)}</p>
                  <p>{rippedWords(each)}</p>
                  {button("tracks", each, "Show tracks", "link")}
                </div>
                <div className="actions">
                  {button("details", each, missing ? addWords[missing] : "Change details", "primary")}
                  {each.details && button("move", each, "Move to library anyway")}
                  {button("delete", each, "Delete")}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {open && rip && open.action === "tracks" && (
        <TracksDialog rip={rip} name={rip.drive_name} onClose={close} />
      )}
      {open && rip && open.action === "delete" && <DeleteDialog rip={rip} onClose={close} />}
      {open && rip && open.action === "move" && (
        <MoveDialog rip={rip} onMoved={() => moved(rip.title)} onClose={close} />
      )}
      {open && rip && open.action === "details" && (
        <DetailsDialog
          title={`Details of ${rip.title}`}
          count={rip.tracks.length}
          rip={open.rip}
          onSave={async (details) => {
            await api.saveDetails(rip.id, details);
            const { various, tracks } = details;
            if (tracks.every((t) => t.title.trim() && (!various || t.artist.trim()))) {
              moved(details.album.trim());
            }
          }}
          onClose={close}
        />
      )}
    </div>
  );
}

function MoveDialog({
  rip,
  onMoved,
  onClose,
}: {
  rip: Rip;
  onMoved: () => void;
  onClose: () => void;
}) {
  const nameless = (rip.details?.tracks ?? []).findIndex((track) => !track.title);
  return (
    <ConfirmDialog
      title="Move this album to your library?"
      action="Move to library"
      keep="Cancel"
      look="primary"
      onConfirm={async () => {
        await api.moveToLibrary(rip.id);
        onMoved();
      }}
      onClose={onClose}
    >
      <p>
        {rip.title}: {enteredWords(rip).toLowerCase()}.{" "}
        {nameless >= 0
          ? `Tracks without a title get names such as “Unknown Track ${nameless + 1}”.`
          : missingNames(rip) === "artists" &&
            "Tracks without an artist get “Unknown Artist”."}
      </p>
      <p className="after-about">
        <strong>gwhipper can't change the album after that.</strong> To add names later, you'd need
        another program.
      </p>
    </ConfirmDialog>
  );
}

/** How the rip went, when and where. */
function rippedWords(rip: Rip): string {
  const done = rip.tracks.filter((track) => !["waiting", "failed"].includes(track.state)).length;
  const how = isWhole(rip)
    ? outcomeWords(rip.tracks)
    : `Only ${done} of ${rip.tracks.length} tracks ripped`;
  const when = rip.ended_at === null ? "" : ` ${dayWords(rip.ended_at)}`;
  return `${how}. Ripped${when} in ${rip.drive_name}.`;
}
