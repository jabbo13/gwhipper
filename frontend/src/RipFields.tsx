import type { ReactNode } from "react";
import type { RipOptions } from "./api";
import { Choices } from "./Choices";
import { Field } from "./Field";
import {
  coverArtHelp,
  coverArtWords,
  ejectHelp,
  ejectWords,
  goingHelp,
  goingWords,
} from "./words";

const MOST_RETRIES = 100;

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
          hint="How many times whipper tries to read a track before giving up. More tries can rescue a scratched disc, but take longer. 0 means no limit: whipper keeps trying until you cancel."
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
        hint="What happens once every try has failed. Either way, the rip counts as failed."
        words={goingWords}
        help={goingHelp}
        value={draft.keep_going ? "go" : "stop"}
        onChoose={(choice) => onChange({ ...draft, keep_going: choice === "go" })}
      >
        {changed("keep_going", normal?.keep_going ? goingWords.go : goingWords.stop)}
      </Choices>
      <Choices
        title="Eject the disc"
        hint="When gwhipper ejects the disc by itself."
        words={ejectWords}
        help={ejectHelp}
        value={draft.eject}
        onChoose={(eject) => onChange({ ...draft, eject })}
      >
        {changed("eject", normal ? ejectWords[normal.eject] : "")}
      </Choices>
      <Choices
        title="Cover art"
        hint="The front cover of the release, if there is one online."
        words={coverArtWords}
        help={coverArtHelp}
        value={draft.cover_art}
        onChoose={(cover_art) => onChange({ ...draft, cover_art })}
      >
        {changed("cover_art", normal ? coverArtWords[normal.cover_art] : "")}
      </Choices>
    </>
  );
}
