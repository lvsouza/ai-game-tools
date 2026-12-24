import { useEffect, useId, useRef } from "react";
import type { ToolField } from "../types";
import { useWorkspace } from "../state/store";
import { FormField } from "./FormControls";
import { usePromptAiActions } from "../hooks/usePromptAiActions";
import { LoaderCircle, WandSparkles } from "lucide-react";

interface PromptTextareaProps {
  toolId: string;
  field?: ToolField;
  label?: string;
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  minRows?: number;
  required?: boolean;
  counter?: boolean;
}

export function PromptTextarea({
  toolId,
  field,
  label,
  placeholder,
  value,
  onChange,
  minRows = 4,
  required,
  counter,
}: PromptTextareaProps) {
  const id = useId();
  const { formRestoring, t } = useWorkspace();
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const text = typeof value === "string" ? value : "";
  const fieldName = field?.name || "prompt";
  const disabled = formRestoring;
  const showCounter =
    counter ?? ["prompt", "text", "lyrics", "negative"].includes(field?.name || "");
  const isRequired = required ?? field?.required;
  const {
    busy,
    actionsBlocked,
    translateTitle,
    improveTitle,
    runAction,
  } = usePromptAiActions({
    toolId,
    fieldName,
    text,
    onChange,
    disabled: formRestoring,
  });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 68), 220)}px`;
  }, [text]);

  return (
    <FormField
      id={id}
      label={label || field?.label}
      required={isRequired}
      hint={field?.help}
      tooltip={field?.tooltip}
      className="prompt-field"
    >
      <div className="prompt-box">
        <textarea
          id={id}
          ref={ref}
          rows={minRows}
          placeholder={placeholder ?? field?.placeholder}
          value={text}
          disabled={disabled || busy !== null}
          onChange={(event) => onChange(event.target.value)}
          spellCheck={false}
        />
        {showCounter && <span className="prompt-count">{t("{count} characters", { count: text.length })}</span>}
        <span className="prompt-actions">
          <button
            type="button"
            className="prompt-action-btn"
            title={translateTitle}
            aria-label={translateTitle}
            disabled={actionsBlocked}
            onClick={() => void runAction("translate")}
          >
            {busy === "translate" ? (
              <LoaderCircle size={12} className="spinner" />
            ) : (
              <span className="prompt-action-glyph">T</span>
            )}
          </button>
          <button
            type="button"
            className="prompt-action-btn"
            title={improveTitle}
            aria-label={improveTitle}
            disabled={actionsBlocked}
            onClick={() => void runAction("improve")}
          >
            {busy === "improve" ? (
              <LoaderCircle size={12} className="spinner" />
            ) : (
              <WandSparkles size={12} />
            )}
          </button>
        </span>
      </div>
    </FormField>
  );
}
