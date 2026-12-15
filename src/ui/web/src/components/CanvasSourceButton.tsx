import { useWorkspace } from "../state/store";
import { useArtifactAsReference } from "./ArtifactViews";
import { pickArtifact } from "../tools/shared";
import type { Artifact, ToolField } from "../types";

interface CanvasSourceButtonProps {
  toolId: string;
  field: ToolField;
  /** Tipos de artifact aceitos (ex.: ["image"] para Editar/3D, ["model"] p/ Rig). */
  types: Artifact["type"][];
}

/**
 * Botão condicional "usar o que está no canvas": reaproveita o artifact
 * primário do job selecionado no viewport como entrada deste campo. Só
 * aparece quando existe um resultado compatível visível no canvas.
 */
export function CanvasSourceButton({ toolId, field, types }: CanvasSourceButtonProps) {
  const { jobs, selectedJobId, selectedAssetKey, formLocked, formRestoring } = useWorkspace();
  const sendAsReference = useArtifactAsReference();

  const job = selectedJobId ? jobs.find((item) => item.id === selectedJobId) : null;
  const canvasArtifact = pickArtifact(
    job ? { id: job.id, tool: job.tool, artifacts: job.artifacts } : null,
    selectedAssetKey
  );
  const artifact =
    canvasArtifact && types.includes(canvasArtifact.type) ? canvasArtifact : null;
  if (!artifact) return null;
  const locked = formLocked || formRestoring;

  const label =
    artifact.type === "model" ? "Usar modelo do canvas" : "Usar imagem do canvas";

  return (
    <button
      type="button"
      className="canvas-ref-btn"
      onClick={() => {
        if (!locked) void sendAsReference(artifact, toolId, field.name, `${label} enviada ao formulário.`);
      }}
      disabled={locked}
      title={`${label} (${artifact.name})`}
    >
      <span className="canvas-ref-dot" />
      {label}
      <span className="canvas-ref-file">{artifact.name}</span>
    </button>
  );
}
