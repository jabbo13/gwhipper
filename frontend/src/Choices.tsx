import { type ReactNode, useId } from "react";
import { Icon } from "./Icon";

/** One choice out of a few, all of them visible. */
export function Choices<T extends string>({
  title,
  hint,
  words,
  value,
  onChoose,
  swatches,
  children,
}: {
  title: string;
  hint?: string;
  words: Record<T, string>;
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
      <div className="choices">
        {(Object.entries(words) as [T, string][]).map(([option, label]) => (
          <label key={option}>
            <input
              type="radio"
              name={id}
              checked={option === value}
              onChange={() => onChoose(option)}
            />
            {swatches && <span className="swatch" data-highlight={option} />}
            {label}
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
