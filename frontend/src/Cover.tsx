import { useState } from "react";

/** A release's cover, or nothing if there isn't one. Decoration only. */
export function Cover({ releaseId }: { releaseId: string | null }) {
  const [missing, setMissing] = useState<string | null>(null);
  if (!releaseId || missing === releaseId) return null;
  return (
    <img
      className="cover"
      src={`/api/covers/${releaseId}`}
      alt=""
      loading="lazy"
      onError={() => setMissing(releaseId)}
    />
  );
}

/** The cover next to an album's name. An empty space keeps the text in line. */
export function Album({
  releaseId,
  title,
  artist,
  children,
}: {
  releaseId: string | null;
  title: string;
  artist: string;
  children?: string | undefined;
}) {
  return (
    <div className="about">
      <div className="sleeve">
        <Cover key={releaseId} releaseId={releaseId} />
      </div>
      <div>
        <p className="album">{title}</p>
        {artist && <p className="quiet">{artist}</p>}
        {children && <p>{children}</p>}
      </div>
    </div>
  );
}
