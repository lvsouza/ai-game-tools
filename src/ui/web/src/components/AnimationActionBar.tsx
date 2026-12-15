import { useState } from "react";
import { api } from "../api/client";
import { animationEngine } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { useWorkspace } from "../state/store";
import { IconDownload, IconLoader } from "./icons";

/** Rodapé fixo da ferramenta Animação: exporta o GLB e salva no histórico. */
export function AnimationActionBar() {
  const state = useAnimationState();
  const { toast, refreshJobs, selectJob, setToolId, getFile } = useWorkspace();
  const [busy, setBusy] = useState(false);

  const selected = state.clips.filter((clip) => clip.selected).length;
  const ready = state.targetBones.length > 0 && state.usableClips > 0;
  const hint =
    state.targetBones.length === 0
      ? "Carregue um modelo rigado"
      : selected === 0
        ? "Selecione ao menos uma animação"
        : state.usableClips === 0
          ? "Mapeie os ossos para gerar tracks"
          : null;

  const handleExport = async () => {
    setBusy(true);
    try {
      const blob = await animationEngine.exportGlb();
      const base = (state.targetName || "modelo").replace(/\.(glb|gltf|fbx)$/i, "");
      const targetFile = getFile("animation.create", "target");
      const sourceFile = getFile("animation.create", "animation_source");
      const job = await api.importArtifact(blob, `${base}-animado.glb`, {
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
      });
      await refreshJobs();
      selectJob(job.id);
      setToolId("animation.create");
      toast("Animação exportada e salva no histórico/assets.", "ok");
    } catch (error) {
      toast(
        `Falha ao exportar: ${error instanceof Error ? error.message : error}`,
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
        title={hint || "Exportar o GLB combinado"}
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
      {hint && <span className="generate-hint">{hint}</span>}
    </div>
  );
}
