import { useState } from "react";
import { api } from "../api/client";
import { animationEngine } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { useWorkspace } from "../state/store";
import { Download, LoaderCircle } from "lucide-react";

/** Fixed footer of the Animation tool: exports the GLB and saves it to history. */
export function AnimationActionBar() {
  const state = useAnimationState();
  const { toast, refreshJobs, selectJob, getFile, t } = useWorkspace();
  const [busy, setBusy] = useState(false);

  const selected = state.clips.filter((clip) => clip.selected).length;
  const ready = state.targetBones.length > 0 && state.usableClips > 0;
  const hint =
    state.targetBones.length === 0
      ? t("Load a rigged model")
      : selected === 0
        ? t("Select at least one animation")
        : state.usableClips === 0
          ? t("Map the bones to generate tracks")
          : null;

  const handleExport = async () => {
    setBusy(true);
    try {
      const blob = await animationEngine.exportGlb();
      const base = (state.targetName || "model").replace(/\.(glb|gltf|fbx)$/i, "");
      const targetFile = getFile("animation.create", "target");
      const sourceFile = getFile("animation.create", "animation_source");
      const job = await api.importArtifact(
        blob,
        `${base}-animado.glb`,
        {
          target: targetFile?.path,
          target_name: state.targetName || targetFile?.name,
          animation_source: sourceFile?.path,
          animation_source_name: sourceFile?.name,
          source_name: state.sourceName,
          source_kind: state.sourceKind,
          source_rig: state.sourceRig,
          catalog_key: state.catalogKey,
          mode: state.mode,
          root_motion: state.rootMotion,
          mapping: state.mapping,
          clips: state.clips.filter((clip) => clip.selected).map((clip) => clip.name),
        },
        "animation.create"
      );
      await refreshJobs();
      selectJob(job.id);
      toast(t("Animation exported and saved to history/assets."), "ok");
    } catch (error) {
      toast(
        t("Failed to export: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="generate-bar">
      <button
        type="button"
        className="btn primary generate-btn"
        onClick={handleExport}
        disabled={busy || !ready}
        title={hint || t("Export the combined GLB")}
      >
        {busy ? (
          <>
            <LoaderCircle size={17} className="spinner" /> {t("Exporting…")}
          </>
        ) : (
          <>
            <Download size={17} /> {t("Export GLB")}
          </>
        )}
      </button>
      {hint && <span className="generate-hint">{hint}</span>}
    </div>
  );
}
