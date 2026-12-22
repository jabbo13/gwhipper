import { type ReactNode, useId } from "react";
import { Icon } from "./Icon";

/** One choice out of a few, all of them visible. */
export function Choices<T extends string>({
  title,
  hint,
  words,
  help,
  value,
  onChoose,
  swatches,
  children,
}: {
  title: string;
  hint?: string;
  words: Record<T, string>;
  /** What each choice does, shown inside it. */
  help?: Record<T, ReactNode>;
  value: T;
  onChoose: (value: T) => void;
  swatches?: boolean;
  children?: ReactNode;
}) {
  const id = useId();
  return (
    <fieldset aria-describedby={hint && id}>
      <legend>{title}</legend>
      {hint && (
        <p className="quiet" id={id}>
          {hint}
        </p>
      )}
      <div className={help ? "choices explained" : "choices"}>
        {(Object.entries(words) as [T, string][]).map(([option, label]) => (
          <label key={option}>
            <input
              type="radio"
              name={id}
              aria-labelledby={`${id}-${option}`}
              aria-describedby={help && `${id}-${option}-help`}
              checked={option === value}
              onChange={() => onChoose(option)}
            />
            {swatches && <span className="swatch" data-highlight={option} />}
            <span>
              <span id={`${id}-${option}`}>{label}</span>
              {help && (
                <span className="quiet" id={`${id}-${option}-help`}>
                  {help[option]}
                </span>
              )}
            </span>
          </label>
        ))}
      </div>
      {children}
    </fieldset>
  );
}

/** Something that is on or off. */
export function Switch({
  label,
  hint,
  on,
  onChange,
}: {
  label: string;
  hint?: string;
  on: boolean;
  onChange: (on: boolean) => void;
}) {
  const id = useId();
  return (
    <div className="switch">
      <span className="box">
        <input
          id={id}
          type="checkbox"
          checked={on}
          aria-describedby={hint && `${id}-hint`}
          onChange={(e) => onChange(e.target.checked)}
        />
        <Icon name="done" />
      </span>
      <div>
        <label htmlFor={id}>{label}</label>
        {hint && (
          <p className="quiet" id={`${id}-hint`}>
            {hint}
          </p>
        )}
      </div>
    </div>
  );
}
