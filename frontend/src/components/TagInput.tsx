"use client";

import { X } from "lucide-react";
import { useId, useState } from "react";

type Props = {
  label: string;
  hint?: string;
  value: string[];
  onChange: (v: string[]) => void;
  placeholder?: string;
  suggestions?: string[];
};

/** Type and press Enter or comma to add. Backspace on an empty field removes the last one. */
export function TagInput({ label, hint, value, onChange, placeholder, suggestions = [] }: Props) {
  const [draft, setDraft] = useState("");
  const id = useId();

  const has = (t: string) => value.some((v) => v.toLowerCase() === t.toLowerCase());
  const add = (raw: string) => {
    const t = raw.trim().replace(/,$/, "");
    if (t && !has(t)) onChange([...value, t]);
    setDraft("");
  };
  const unused = suggestions.filter((s) => !has(s)).slice(0, 7);

  return (
    <div className="field">
      <label htmlFor={id}>
        {label} {hint && <span className="field-hint">{hint}</span>}
      </label>
      <div className="tags">
        {value.map((v) => (
          <span className="tag" key={v}>
            {v}
            <button type="button" aria-label={`Remove ${v}`} onClick={() => onChange(value.filter((x) => x !== v))}>
              <X size={14} strokeWidth={1.5} />
            </button>
          </span>
        ))}
        <input
          id={id}
          value={draft}
          placeholder={value.length ? "" : placeholder}
          onChange={(e) => (e.target.value.endsWith(",") ? add(e.target.value) : setDraft(e.target.value))}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add(draft);
            } else if (e.key === "Backspace" && !draft && value.length) {
              onChange(value.slice(0, -1));
            }
          }}
          onBlur={() => draft && add(draft)}
        />
      </div>
      {unused.length > 0 && (
        <div className="suggest" aria-label={`Suggested ${label.toLowerCase()}`}>
          {unused.map((s) => (
            <button type="button" key={s} onClick={() => add(s)}>+ {s}</button>
          ))}
        </div>
      )}
    </div>
  );
}
