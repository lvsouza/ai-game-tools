import { useState } from "react";
import { IconSparkles, IconLoader, IconRefresh } from "./icons";
import { useWorkspace, useTool } from "../state/store";
import { useSubmitJob } from "../hooks/useSubmitJob";

interface GenerateBarProps {
  toolId: string;
  busy?: boolean;
}

/** Prominent generation button + contextual clear; cancellation lives in the topbar queue. */
export function GenerateBar({ toolId }: GenerateBarProps) {
  const tool = useTool(toolId);
  const { formLocked, formRestoring, clearToolForm, t } = useWorkspace();
  const submit = useSubmitJob(tool);
  const [sending, setSending] = useState(false);

  if (!tool) return null;

  const linked = formLocked && !formRestoring;
  const label = linked
    ? tool.ui?.generateAgain === "outra"
      ? t("Generate another")
      : t("Generate new")
    : t("Generate");

  const handleClick = async () => {
    if (formRestoring || sending) return;
    setSending(true);
    try {
      await submit();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="generate-bar">
      <button
        type="button"
        className="btn primary generate-btn"
        onClick={handleClick}
        disabled={sending || formRestoring}
        title={
          formRestoring
            ? t("Loading the selected asset parameters…")
            : linked
              ? t("Generate again with the current form fields")
              : t("Generate")
        }
      >
        {sending ? (
          <>
            <IconLoader size={17} className="spinner" /> {t("Sending…")}
          </>
        ) : (
          <>
            <IconSparkles size={17} /> {label}
          </>
        )}
      </button>
      <button
        type="button"
        className="btn subtle generate-clear"
        onClick={() => clearToolForm(tool.id)}
        disabled={sending || formRestoring}
        title={t("Clear form fields")}
      >
        <IconRefresh size={15} /> {t("Clear")}
      </button>
    </div>
  );
}
