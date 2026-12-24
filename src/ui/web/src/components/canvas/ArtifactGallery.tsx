import { assetName } from "../../tools/shared";
import { useWorkspace } from "../../state/store";
import type { Artifact, JobSummary } from "../../types";
import { AudioWaveform, Box, File } from "lucide-react";
import { ASSET_DRAG_TYPE, assetDragPayload } from "../../utils/assetDrag";

interface ArtifactGalleryProps {
  artifacts: Artifact[];
  selectedUrl?: string;
  job?: Pick<JobSummary, "id" | "thumbnail_url" | "tool"> | null;
  onSelect: (artifact: Artifact) => void;
}

type Translate = (key: string, params?: Record<string, string | number>) => string;

function roleLabel(artifact: Artifact, index: number, t: Translate): string {
  if (artifact.role === "texture") return t("Texture");
  if (artifact.role === "cutout") return t("No background");
  if (artifact.role === "normal-map") return "Normal";
  if (artifact.role === "preview") return t("Preview");
  if (artifact.role === "lod") return "LOD";
  if (artifact.role === "model") return t("Model");
  if (artifact.type === "image") return t("Variation {index}", { index: index + 1 });
  if (artifact.type === "audio") return t("Audio");
  if (artifact.type === "model") return t("Model");
  return t("File");
}

function isTextureLike(artifact: Artifact, job?: Pick<JobSummary, "tool"> | null): boolean {
  if (artifact.role === "texture" || artifact.role === "normal-map") return true;
  const lower = artifact.name.toLowerCase();
  if (lower.includes("normal") || lower.includes("texture")) return true;
  return job?.tool === "model3d.texture" && artifact.type === "image";
}

export function ArtifactGallery({
  artifacts,
  selectedUrl,
  job,
  onSelect,
}: ArtifactGalleryProps) {
  const { t } = useWorkspace();
  return (
    <div className="artifact-gallery artifact-gallery-dock" role="listbox" aria-label={t("Job assets")}>
      {artifacts.map((artifact, index) => {
        const selected = artifact.url === selectedUrl;
        const texture = isTextureLike(artifact, job);
        const label = roleLabel(artifact, index, t);
        return (
          <button
            key={artifact.url}
            type="button"
            role="option"
            aria-selected={selected}
            className={`artifact-tile${selected ? " active" : ""}${texture ? " texture" : ""}`}
            title={`${assetName(artifact)} · ${label}${job ? ` · ${t("Drag this asset")}` : ""}`}
            draggable={!!job}
            onDragStart={(event) => {
              if (!job || !event.dataTransfer) return;
              event.dataTransfer.setData(ASSET_DRAG_TYPE, assetDragPayload(job, artifact));
              event.dataTransfer.effectAllowed = "copy";
            }}
            onClick={() => onSelect(artifact)}
          >
            <span className="artifact-tile-media">
              {artifact.type === "image" ? (
                <img
                  src={artifact.url}
                  alt={assetName(artifact)}
                  loading="lazy"
                  draggable={false}
                  className={texture ? "contain" : "cover"}
                />
              ) : artifact.type === "model" ? (
                job?.thumbnail_url && (artifact.primary || artifact.role === "model") ? (
                  <img
                    src={job.thumbnail_url}
                    alt={assetName(artifact)}
                    loading="lazy"
                    draggable={false}
                    className="contain model-thumb"
                  />
                ) : (
                  <span className="artifact-tile-fallback">
                    <Box size={22} />
                  </span>
                )
              ) : artifact.type === "audio" ? (
                <span className="artifact-tile-fallback audio">
                  <AudioWaveform size={20} />
                  <span className="artifact-mini-wave" aria-hidden="true">
                    {Array.from({ length: 9 }, (_, bar) => (
                      <i key={bar} style={{ height: `${22 + ((bar * 17 + index * 9) % 52)}%` }} />
                    ))}
                  </span>
                </span>
              ) : (
                <span className="artifact-tile-fallback">
                  <File size={20} />
                </span>
              )}
              <span className="artifact-tile-role">{label}</span>
              <span className="artifact-tile-index">{index + 1}</span>
            </span>
            <span className="artifact-tile-name">{assetName(artifact)}</span>
          </button>
        );
      })}
    </div>
  );
}
