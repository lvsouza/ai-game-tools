import { useEffect, useId, useRef, useState } from "react";
import { api } from "../api/client";
import type { ToolField } from "../types";
import { useWorkspace } from "../state/store";
import { FormField } from "./FormControls";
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
  const { formRestoring, localaiReady, toast, t } = useWorkspace();
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const seqRef = useRef(0);
  const [busy, setBusy] = useState<"translate" | "improve" | null>(null);
  const text = typeof value === "string" ? value : "";
  const disabled = formRestoring;
  const showCounter =
    counter ?? ["prompt", "text", "lyrics", "negative"].includes(field?.name || "");
  const isRequired = required ?? field?.required;
  const fieldName = field?.name || "prompt";

  useEffect(() => {
    return () => {
      seqRef.current += 1;
    };
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 68), 220)}px`;
  }, [text]);

  const runAction = async (kind: "translate" | "improve") => {
    const input = text.trim();
    if (!input || disabled || busy || !localaiReady || !toolId) return;
    const seq = ++seqRef.current;
    setBusy(kind);
    try {
      const result =
        kind === "translate"
          ? await api.translatePrompt({ text: input, tool_id: toolId, field: fieldName })
          : await api.improvePrompt({ text: input, tool_id: toolId, field: fieldName });
      if (seq !== seqRef.current) return;
      if (result.trim()) onChange(result.trim());
    } catch (error) {
      if (seq !== seqRef.current) return;
      const detail = error instanceof Error ? error.message : String(error);
      toast(
        kind === "translate"
          ? t("Failed to translate prompt: {error}", { error: detail })
          : t("Failed to improve prompt: {error}", { error: detail }),
        "error"
      );
    } finally {
      if (seq === seqRef.current) setBusy(null);
    }
  };

  const missingAiTitle = !localaiReady
    ? t("Local AI unavailable — install the runtime and Qwen3-4B in Settings → Other")
    : "";
  const emptyTitle = !text.trim() ? t("Type a prompt first") : "";
  const actionsBlocked = disabled || busy !== null || !localaiReady || !text.trim() || !toolId;
  const translateTitle =
    busy === "translate"
      ? t("Translating…")
      : missingAiTitle || emptyTitle || t("Translate to English");
  const improveTitle =
    busy === "improve"
      ? t("Improving prompt…")
      : missingAiTitle ||
        emptyTitle ||
        t("Improve prompt (translates to English and applies the tool's best practices)");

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
