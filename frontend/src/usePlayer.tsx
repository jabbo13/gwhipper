import { useRef, useState } from "react";
import type { Rip, Track } from "./api";
import { Icon } from "./Icon";
import { isDone } from "./words";

const PLAYABLE = new Set(["ripped", "accurate", "no_match", "not_in_database"]);

/** Plays the tracks of one rip, one at a time. */
export function usePlayer(rip: Rip, hasTracks = isDone(rip) || rip.has_files) {
  const audio = useRef<HTMLAudioElement>(null);
  const [track, setTrack] = useState<Track | null>(null);
  const [playing, setPlaying] = useState(false);
  const [problem, setProblem] = useState(false);
  const available = rip.state !== "ripping" && hasTracks;

  function press(chosen: Track) {
    const element = audio.current;
    if (!element) return;
    if (chosen.number !== track?.number || problem) {
      setTrack(chosen);
      setProblem(false);
      element.src = `/api/rips/${rip.id}/tracks/${chosen.number}`;
    } else if (playing) {
      element.pause();
      return;
    }
    // If it can't be played, "onError" says so.
    element.play().catch(() => undefined);
  }

  const button = (each: Track) => {
    if (!available || !PLAYABLE.has(each.state)) return <span className="play" />;
    const now = playing && each.number === track?.number;
    return (
      <button
        type="button"
        className="play"
        aria-label={`${now ? "Pause" : "Play"} ${each.number}. ${each.title}`}
        onClick={() => press(each)}
      >
        <Icon name={now ? "pause" : "play"} />
      </button>
    );
  };

  const player = available && rip.tracks.some((each) => PLAYABLE.has(each.state)) && (
    <section className="player" aria-label="Player">
      <p className="one-line">
        {track ? `${track.number}. ${track.title}` : "Press play next to a track to listen to it."}
      </p>
      {/* oxlint-disable-next-line jsx-a11y/media-has-caption -- music from someone's own CD has none */}
      <audio
        ref={audio}
        controls
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onError={() => {
          setPlaying(false);
          setProblem(true);
        }}
      />
      <div role="alert">
        {problem && (
          <p className="error">
            This track can't be played. Its files may have been moved or renamed.
          </p>
        )}
      </div>
    </section>
  );
  return { available, button, player };
}
