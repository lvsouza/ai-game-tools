import { useEffect, useRef, useState } from "react";

export function NumField({
  label,
  value,
  step = 1,
  min,
  max,
  disabled,
  onChange,
}: {
  label: string;
  value: number;
  step?: number;
  min?: number;
  max?: number;
  disabled?: boolean;
  onChange: (value: number) => void;
}) {
  const display = Number.isFinite(value) ? Math.round(value * 1000) / 1000 : 0;
  const [text, setText] = useState(String(display));
  const inputRef = useRef<HTMLInputElement | null>(null);
  useEffect(() => {
    if (document.activeElement !== inputRef.current) setText(String(display));
  }, [display]);
  return (
    <label className="ardy-num-field">
      <span>{label}</span>
      <input
        ref={inputRef}
        type="number"
        step={step}
        min={min}
        max={max}
        value={text}
        disabled={disabled}
        onFocus={() => setText(String(display))}
        onChange={(event) => {
          const raw = event.target.value;
          setText(raw);
          const next = Number(raw);
          if (raw !== "" && Number.isFinite(next)) onChange(next);
        }}
        onBlur={() => setText(String(display))}
      />
    </label>
  );
}
