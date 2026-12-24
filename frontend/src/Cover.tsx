import { type ReactNode, useState } from "react";
import { Dots } from "./Dots";

interface Pictured {
  releaseId: string | null;
  /** The ID of its release group. */
  group?: string | undefined;
}

/** A release's cover, or the one of its release group, or nothing. Decoration only. */
export function Cover({
  releaseId,
  group,
  onBorrowed,
}: Pictured & {
  /** The release has no cover, and the one of its release group is shown. */
  onBorrowed?: () => void;
}) {
  const [missing, setMissing] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const own = `/api/covers/${releaseId}`;
  const source = [own, ...(group ? [`${own}/group/${group}`] : [])][missing];
  if (!releaseId || !source) return null;
  return (
    <>
      {/* Asking for one and then the other can take seconds. */}
      {!loaded && (
        <span className="loading" aria-hidden="true">
          <span>
            Loading
            <Dots />
          </span>
        </span>
      )}
      <img
        key={source}
        className="cover"
        src={source}
        alt=""
        loading="lazy"
        onLoad={() => {
          setLoaded(true);
          if (missing) onBorrowed?.();
        }}
        onError={() => setMissing(missing + 1)}
      />
    </>
  );
}

/** A cover, and a note under it if it isn't the release's own. Empty space keeps the text in line. */
export function Sleeve({ releaseId, group }: Pictured) {
  const [borrowed, setBorrowed] = useState(false);
  return (
    <span className="sleeve-column">
      <span className="sleeve">
        <Cover releaseId={releaseId} group={group} onBorrowed={() => setBorrowed(true)} />
      </span>
      {borrowed && (
        <span className="quiet borrowed">No release image. Image taken from release group.</span>
      )}
    </span>
  );
}

/** The cover next to an album's name. */
export function Album({
  releaseId,
  group,
  title,
  artist,
  also,
  children,
}: Pictured & {
  title: string;
  artist: string;
  /** Less important than what the children say. */
  also?: string;
  children?: ReactNode;
}) {
  return (
    <div className="about">
      <Sleeve key={releaseId} releaseId={releaseId} group={group} />
      <div>
        <p className="album">{title}</p>
        {artist && <p className="quiet">{artist}</p>}
        {children && <p>{children}</p>}
        {also && <p className="quiet">{also}</p>}
      </div>
    </div>
  );
}
