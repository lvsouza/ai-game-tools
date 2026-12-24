import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";

interface PromptAiOptions {
  toolId: string;
  fieldName?: string;
  text: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}

export type PromptAiAction = "translate" | "improve";

export function usePromptAiActions({
  toolId,
  fieldName = "prompt",
  text,
  onChange,
  disabled = false,
}: PromptAiOptions) {
  const { formRestoring, localaiReady, toast, t } = useWorkspace();
  const seqRef = useRef(0);
  const [busy, setBusy] = useState<PromptAiAction | null>(null);
  const blocked = disabled || formRestoring;

  useEffect(() => {
    return () => {
      seqRef.current += 1;
    };
  }, []);

  const cancel = () => {
    seqRef.current += 1;
    setBusy(null);
  };

  const runAction = async (kind: PromptAiAction) => {
    const input = text.trim();
    if (!input || blocked || busy || !localaiReady || !toolId) return;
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
  const actionsBlocked =
    blocked || busy !== null || !localaiReady || !text.trim() || !toolId;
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

  return {
    busy,
    actionsBlocked,
    translateTitle,
    improveTitle,
    runAction,
    cancel,
  };
}
