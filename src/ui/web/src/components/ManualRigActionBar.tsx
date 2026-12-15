import { useState } from "react";
import { api } from "../api/client";
import { manualRigEngine } from "../rig/rigEngine";
import { useManualRigState } from "../rig/useManualRig";
import { useWorkspace } from "../state/store";
import { IconDownload, IconLoader } from "./icons";

/** Rodapé do rig manual: bind/skin e exportação para Assets. */
export function ManualRigActionBar() {
  const state = useManualRigState();
  const { getFile, toast, refreshJobs, selectJob } = useWorkspace();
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
        toast("Bind e pesos calculados.", "ok");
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
      const base = (model?.name || "modelo").replace(/\.(glb|gltf|fbx)$/i, "");
      const current = manualRigEngine.getState();
      const job = await api.importArtifact(blob, `${base}-rigged.glb`, {
        model: model?.path,
        model_name: model?.name,
        preset: current.presetId,
        hand_type: current.handType,
        skeleton_scale: current.skeletonScale,
        head_correction: current.headCorrection,
        head_plane_height: current.headPlaneHeight,
        weight_painted_vertices: current.weightPaintedCount,
        clips: current.selectedClipIds,
      });
      await refreshJobs();
      selectJob(job.id);
      toast("Modelo rigado exportado para Assets.", "ok");
    } catch (error) {
      toast(
        `Falha ao exportar: ${error instanceof Error ? error.message : error}`,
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
              <IconLoader size={17} className="spinner" /> Calculando…
            </>
          ) : (
            <>Calcular pesos (Bind)</>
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
              ? "Carregue modelo e escolha um preset"
              : !state.skinReady
                ? "Calcule os pesos antes de exportar"
                : "Exportar GLB rigado"
          }
        >
          {busy ? (
            <>
              <IconLoader size={17} className="spinner" /> Exportando…
            </>
          ) : (
            <>
              <IconDownload size={17} /> Exportar GLB
            </>
          )}
        </button>
      )}
    </div>
  );
}
