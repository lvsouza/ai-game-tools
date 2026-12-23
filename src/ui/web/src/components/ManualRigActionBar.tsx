import { useState } from "react";
import { api } from "../api/client";
import { manualRigEngine } from "../rig/rigEngine";
import { useManualRigState } from "../rig/useManualRig";
import { useWorkspace } from "../state/store";
import { Download, LoaderCircle } from "lucide-react";

/** Manual rig footer: bind/skin and export to Assets. */
export function ManualRigActionBar() {
  const state = useManualRigState();
  const { getFile, toast, refreshJobs, selectJob, t } = useWorkspace();
  const [busy, setBusy] = useState(false);

  const needsBind =
    state.modelLoaded &&
    state.skeletonLoaded &&
    (!state.skinReady || state.skinDirty);

  const handleBind = async () => {
    setBusy(true);
    try {
      await manualRigEngine.bindSkin();
      if (manualRigEngine.getState().skinReady) {
        toast(t("Bind and weights computed."), "ok");
      }
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async () => {
    setBusy(true);
    try {
      const blob = await manualRigEngine.exportGlb();
      const model = getFile("rig.manual", "model");
      const base = (model?.name || "model").replace(/\.(glb|gltf|fbx)$/i, "");
      const current = manualRigEngine.getState();
      const job = await api.importArtifact(
        blob,
        `${base}-rigged.glb`,
        {
          model: model?.path,
          model_name: model?.name,
          preset: current.presetId,
          hand_type: current.handType,
          skeleton_scale: current.skeletonScale,
          head_correction: current.headCorrection,
          head_plane_height: current.headPlaneHeight,
          weight_painted_vertices: current.weightPaintedCount,
          clips: current.selectedClipIds,
        },
        "rig.manual"
      );
      await refreshJobs();
      selectJob(job.id);
      toast(t("Rigged model exported to Assets."), "ok");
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

  const disabled =
    busy ||
    !state.modelLoaded ||
    !state.skeletonLoaded ||
    state.skinning ||
    state.exporting;

  return (
    <div className="generate-bar">
      {needsBind ? (
        <button
          type="button"
          className="btn primary generate-btn"
          onClick={() => void handleBind()}
          disabled={disabled}
        >
          {busy || state.skinning ? (
            <>
              <LoaderCircle size={17} className="spinner" /> {t("Computing…")}
            </>
          ) : (
            <>{t("Compute weights (Bind)")}</>
          )}
        </button>
      ) : (
        <button
          type="button"
          className="btn primary generate-btn"
          onClick={() => void handleExport()}
          disabled={disabled || !state.skinReady}
          title={
            !state.modelLoaded || !state.skeletonLoaded
              ? t("Load a model and choose a preset")
              : !state.skinReady
                ? t("Compute the weights before exporting")
                : t("Export rigged GLB")
          }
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
      )}
    </div>
  );
}
