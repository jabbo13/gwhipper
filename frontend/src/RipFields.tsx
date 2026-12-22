import type { ReactNode } from "react";
import type { RipOptions } from "./api";
import { Choices } from "./Choices";
import { Field } from "./Field";
import { coverArtWords, ejectWords } from "./words";

const MOST_RETRIES = 100;
const goingWords = { stop: "Stop", go: "Keep going" };

/** What is typed, which may not be a number yet. */
export type RipDraft = Omit<RipOptions, "max_retries"> & { max_retries: string };

export const toDraft = (options: RipOptions): RipDraft => ({
  ...options,
  max_retries: String(options.max_retries),
});

export function fromDraft(draft: RipDraft): RipOptions | null {
  const text = draft.max_retries.trim();
  if (!/^\d{1,3}$/.test(text) || Number(text) > MOST_RETRIES) return null;
  return { ...draft, max_retries: Number(text) };
}

export const RETRIES_ERROR = `Enter a whole number from 0 to ${MOST_RETRIES}.`;

/** The settings that every rip has. With `usual`, changes from it are marked. */
export function RipFields({
  draft,
  usual,
  retriesError,
  onChange,
  onRetriesDone,
}: {
  draft: RipDraft;
  usual?: RipOptions;
  retriesError?: string | undefined;
  onChange: (draft: RipDraft) => void;
  onRetriesDone?: () => void;
}) {
  const normal = usual && toDraft(usual);
  function changed(name: keyof RipDraft, words: string): ReactNode {
    if (!normal || normal[name] === draft[name]) return null;
    return (
      <p className="changed">
        <strong>Changed for this rip.</strong> <span>Usually {words}.</span>{" "}
        <button
          type="button"
          className="link"
          onClick={() => onChange({ ...draft, [name]: normal[name] })}
        >
          Use the usual setting
        </button>
      </p>
    );
  }
  return (
    <>
      <div className="retries">
        <Field
          label="Max retries"
          hint="How many times whipper tries a track before giving up on it. 0 means no limit."
          inputMode="numeric"
          autoComplete="off"
          maxLength={3}
          value={draft.max_retries}
          error={retriesError}
          onChange={(e) => onChange({ ...draft, max_retries: e.target.value })}
          onBlur={onRetriesDone}
        />
        {changed("max_retries", normal?.max_retries ?? "")}
      </div>
      <Choices
        title="If a track can't be read"
        hint="Keep going skips that track and rips the rest. Either way, the rip counts as failed."
        words={goingWords}
        value={draft.keep_going ? "go" : "stop"}
        onChoose={(choice) => onChange({ ...draft, keep_going: choice === "go" })}
      >
        {changed("keep_going", normal?.keep_going ? goingWords.go : goingWords.stop)}
      </Choices>
      <Choices
        title="Eject the disc"
        hint="Success ejects it only after a successful rip."
        words={ejectWords}
        value={draft.eject}
        onChoose={(eject) => onChange({ ...draft, eject })}
      >
        {changed("eject", normal ? ejectWords[normal.eject] : "")}
      </Choices>
      <Choices
        title="Cover art"
        hint="Complete saves an image file and puts the cover inside every track."
        words={coverArtWords}
        value={draft.cover_art}
        onChoose={(cover_art) => onChange({ ...draft, cover_art })}
      >
        {changed("cover_art", normal ? coverArtWords[normal.cover_art] : "")}
      </Choices>
    </>
  );
}
