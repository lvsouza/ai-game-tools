import { useEffect, useState } from "react";
import { Eraser, LoaderCircle, Sparkles } from "lucide-react";
import { api, ApiError } from "../../api/client";
import { useWorkspace, useTool } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import {
  animationExportReady,
  animationIsBusy,
  buildExportVariationManifest,
  collectSharedArdyValues,
  uploadJsonFile,
} from "../../ardy/timeline";
import { exportArdyGlb } from "../../ardy/exportGlb";
import { useArdyEditorJob } from "../../ardy/useArdyEditorJob";
import { modelFps } from "../../ardy/types";
import { flushArdySession } from "../../ardy/session";

/**
 * Footer action for ARDY:
 * - target missing / no clips: "Open editor"
 * - with generated animations: final export (client-side GLB; heavy/failure
 *   cases append an export variation to the same editor job).
 */
export function ArdyFooterBar() {
  const tool = useTool("animation.ardy");
  const snapshot = useArdyStore();
  const {
    getFile,
    getValue,
    getRandomSeed,
    setValue,
    selectJob,
    refreshJobs,
    toast,
    t,
    formRestoring,
    clearToolForm,
    selectedJobId,
  } = useWorkspace();
  const [exporting, setExporting] = useState(false);
  const [exportStatus, setExportStatus] = useState<string | null>(null);
  const targetMeta = tool ? getFile(tool.id, "target") : undefined;
  const targetPath = targetMeta?.path || "";
  const targetName = targetMeta?.name || "model.glb";
  const targetUrl = targetMeta?.blobUrl || "";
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
  const readyClipAnimations = snapshot.animations.filter((item) => Boolean(item.clip));
  const hasClips = readyClipAnimations.length > 0;
  const promptAnimations = snapshot.animations.filter((item) =>
    item.prompts.some((prompt) => prompt.text.trim().length > 0)
  );
  const pendingAnimations = promptAnimations.filter((item) => !animationExportReady(item));
  const allReady = pendingAnimations.length === 0;
  const anyAnimationBusy = snapshot.animations.some(animationIsBusy);
  const busy = exporting || anyAnimationBusy || Boolean(snapshot.jobProgress);
  const editorVisible = Boolean(
    snapshot.hydrated &&
      snapshot.viewMode === "editor" &&
      snapshot.editorOpen &&
      (!selectedJobId || snapshot.editorJobId === selectedJobId)
  );
  const editorTitle = t(
    "The editor is open — use Generate animations inside the editor, or return to preview to export."
  );

  const openEditor = () => {
    if (!hasTarget) return;
    ardyStore.setEditorOpen(true);
    ardyStore.setViewMode("editor");
    selectJob(null);
    flushArdySession();
  };

  const submitExportVariation = async () => {
    const state = ardyStore.getSnapshot();
    const formApi = { getValue, getFile, getRandomSeed, setValue };
    const { values, missing } = collectSharedArdyValues(tool, formApi);
    if (missing.length > 0) {
      toast(
        t("Fill in the required fields: {fields}", { fields: missing.join(", ") }),
        "error"
      );
      return;
    }
    values.target = targetPath;
    const manifest = buildExportVariationManifest(state);
    const uploaded = await uploadJsonFile("ardy-export-variation.json", manifest);
    values.variation = uploaded.path;
    let job = null as Awaited<ReturnType<typeof api.createJob>> | null;
    if (state.editorJobId) {
      try {
        job = await api.appendVariation(state.editorJobId, {
          values,
          advanced: "",
        });
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) throw error;
        ardyStore.setEditorJob(null);
      }
    }
    if (!job) {
      job = await api.createJob({ tool: tool.id, values, advanced: "" });
      ardyStore.setEditorJob(job.id);
    }
    ardyStore.setJobProgress(t("Export variation queued…"));
    void refreshJobs();
    toast(t("Export variation queued in the editor job."), "ok");
  };

  const submitFinal = async () => {
    if (!hasTarget || !hasClips || exporting) return;
    if (anyAnimationBusy) return;
    if (!allReady) {
      toast(t("Generate the pending animation tabs before exporting."), "error");
      return;
    }
    const state = ardyStore.getSnapshot();
    const animations = state.animations.filter((item) => Boolean(item.clip));
    if (animations.length === 0) return;
    setExporting(true);
    setExportStatus(t("Exporting GLB…"));
    try {
      const tooHeavy =
        !targetUrl ||
        !state.editorJobId ||
        (targetMeta?.size || 0) > 180_000_000 ||
        animations.length > 12;
      if (!tooHeavy) {
        try {
          const blob = await exportArdyGlb({
            targetUrl,
            targetName,
            animations,
            alignGround: state.groundAlignment.enabled,
            onProgress: (message) => setExportStatus(t(message)),
          });
          const base = targetName.replace(/\.(glb|gltf|fbx)$/i, "") || "model";
          const job = await api.attachExportArtifact(
            state.editorJobId as string,
            blob,
            `${base}-animations.glb`,
            {
              target: targetPath,
              animations: animations.map((item) => item.name),
            }
          );
          ardyStore.setFinalExportReady(true);
          ardyStore.setViewMode("preview");
          await refreshJobs();
          selectJob(job.id, { preserveForm: true });
          flushArdySession();
          toast(t("Final GLB exported."), "ok");
          return;
        } catch (error) {
          toast(
            t("Client export could not finish; using an export variation in the editor job."),
            "info"
          );
        }
      }
      await submitExportVariation();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    } finally {
      setExporting(false);
      setExportStatus(null);
    }
  };

  return (
    <div className="generate-bar ardy-footer-bar">
      {!hasClips ? (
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
      ) : (
        <button
          type="button"
          className="btn primary generate-btn"
          onClick={() => void submitFinal()}
          disabled={busy || !hasTarget || !allReady || editorVisible}
          title={
            editorVisible
              ? editorTitle
              : exportStatus ||
                (busy
                  ? t("Waiting for ARDY…")
                  : !allReady
                    ? t("Generate the pending animation tabs before exporting.")
                    : t("Export a new GLB with all named animations"))
          }
        >
          {busy ? (
            <>
              <LoaderCircle size={17} className="spinner" />{" "}
              {exportStatus || t("Generating…")}
            </>
          ) : (
            <>
              <Sparkles size={17} /> {t("Generate")}
            </>
          )}
        </button>
      )}
      <button
        type="button"
        className="btn subtle generate-clear"
        onClick={() => clearToolForm(tool.id)}
        disabled={exporting || formRestoring}
        title={t("Clear form fields")}
      >
        <Eraser size={15} /> {t("Clear")}
      </button>
    </div>
  );
}
