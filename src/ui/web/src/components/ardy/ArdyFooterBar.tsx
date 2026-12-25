import { useEffect } from "react";
import { Eraser, LoaderCircle, Sparkles } from "lucide-react";
import { useWorkspace, useTool } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import { animationIsBusy } from "../../ardy/timeline";
import { useArdyEditorJob } from "../../ardy/useArdyEditorJob";
import { modelFps } from "../../ardy/types";
import { flushArdySession } from "../../ardy/session";

export function ArdyFooterBar() {
  const tool = useTool("animation.ardy");
  const snapshot = useArdyStore();
  const {
    getFile,
    getValue,
    selectJob,
    t,
    formRestoring,
    clearToolForm,
    selectedJobId,
  } = useWorkspace();
  const targetMeta = tool ? getFile(tool.id, "target") : undefined;
  const targetPath = targetMeta?.path || "";
  const model = tool ? String(getValue(tool.id, "model") || "soma") : "soma";
  const fps = modelFps(model);
  const maxPromptSecondsRaw = tool
    ? getValue(tool.id, "max_prompt_seconds")
    : 10;
  const maxPromptSecondsNumeric = Number(maxPromptSecondsRaw);
  const configuredMaxPromptSeconds =
    maxPromptSecondsRaw !== "" &&
    maxPromptSecondsRaw !== undefined &&
    maxPromptSecondsRaw !== null &&
    Number.isFinite(maxPromptSecondsNumeric) &&
    maxPromptSecondsNumeric > 0
      ? Math.min(60, maxPromptSecondsNumeric)
      : null;

  useArdyEditorJob(snapshot.editorJobId);

  useEffect(() => {
    if (!tool || formRestoring || configuredMaxPromptSeconds === null) return;
    ardyStore.setMaxPromptSeconds(configuredMaxPromptSeconds);
  }, [tool, formRestoring, configuredMaxPromptSeconds]);

  useEffect(() => {
    if (!tool || formRestoring || !snapshot.hydrated) return;
    ardyStore.setTarget(targetPath || null, fps);
    if (
      targetPath &&
      snapshot.animations.length === 0 &&
      snapshot.fps !== fps
    ) {
      ardyStore.setFps(fps);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetPath, fps, tool?.id, snapshot.animations.length, formRestoring, snapshot.hydrated]);

  if (!tool) return null;

  const hasTarget = Boolean(targetPath);
  const anyAnimationBusy = snapshot.animations.some(animationIsBusy);
  const editorVisible = Boolean(
    snapshot.hydrated &&
      snapshot.viewMode === "editor" &&
      snapshot.editorOpen &&
      (!selectedJobId || snapshot.editorJobId === selectedJobId)
  );
  const editorTitle = t(
    "The editor is open — use Generate animations inside the editor, or return to preview."
  );

  const openEditor = () => {
    if (!hasTarget) return;
    ardyStore.setEditorOpen(true);
    ardyStore.setViewMode("editor");
    selectJob(null);
    flushArdySession();
  };

  return (
    <div className="generate-bar ardy-footer-bar">
      <button
        type="button"
        className="btn primary generate-btn"
        onClick={openEditor}
        disabled={!hasTarget || anyAnimationBusy || editorVisible}
        title={
          editorVisible
            ? editorTitle
            : hasTarget
              ? t("Open the ARDY timeline editor")
              : t("Upload a rigged model first")
        }
      >
        {anyAnimationBusy ? (
          <>
            <LoaderCircle size={17} className="spinner" /> {t("Generating…")}
          </>
        ) : (
          <>
            <Sparkles size={17} /> {t("Open editor")}
          </>
        )}
      </button>
      <button
        type="button"
        className="btn subtle generate-clear"
        onClick={() => clearToolForm(tool.id)}
        disabled={formRestoring}
        title={t("Clear form fields")}
      >
        <Eraser size={15} /> {t("Clear")}
      </button>
    </div>
  );
}
