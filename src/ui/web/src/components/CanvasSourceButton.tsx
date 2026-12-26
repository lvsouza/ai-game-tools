import { useWorkspace } from "../state/store";
import { useArtifactAsReference } from "./ArtifactViews";
import { pickArtifact } from "../tools/shared";
import { artifactSupportsField } from "../utils/assetDrag";
import type { Artifact, ToolField } from "../types";

interface CanvasSourceButtonProps {
  toolId: string;
  field: ToolField;
  /** Accepted artifact types (e.g. ["image"] for Edit/3D, ["model"] for Rig). */
  types: Artifact["type"][];
}

/**
 * Conditional "use what's in the canvas" button: reuses the primary artifact
 * of the job selected in the viewport as input for this field. Only appears
 * when there is a compatible result visible in the canvas.
 */
export function CanvasSourceButton({ toolId, field, types }: CanvasSourceButtonProps) {
  const { jobs, selectedJobId, selectedAssetKey, formRestoring, t } = useWorkspace();
  const sendAsReference = useArtifactAsReference();

  const job = selectedJobId ? jobs.find((item) => item.id === selectedJobId) : null;
  const canvasArtifact = pickArtifact(
    job ? { id: job.id, tool: job.tool, artifacts: job.artifacts } : null,
    selectedAssetKey
  );
  const artifact =
    canvasArtifact &&
    types.includes(canvasArtifact.type) &&
    artifactSupportsField(canvasArtifact, field)
      ? canvasArtifact
      : null;
  if (!artifact) return null;
  const locked = formRestoring;

  const label =
    artifact.type === "model"
      ? t("Use model from canvas")
      : artifact.type === "audio"
        ? t("Use audio from canvas")
        : t("Use image from canvas");

  return (
    <button
      type="button"
      className="canvas-ref-btn"
      onClick={() => {
        if (!locked)
          void sendAsReference(
            artifact,
            toolId,
            field.name,
            t("{label} sent to the form.", { label }),
            job?.id
          );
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
