import { assetName } from "../../tools/shared";
import type { Artifact, JobSummary } from "../../types";
import { IconCube, IconFile, IconWave } from "../icons";

interface ArtifactGalleryProps {
  artifacts: Artifact[];
  selectedUrl?: string;
  job?: Pick<JobSummary, "thumbnail_url" | "tool"> | null;
  onSelect: (artifact: Artifact) => void;
}

function roleLabel(artifact: Artifact, index: number): string {
  if (artifact.role === "texture") return "Textura";
  if (artifact.role === "cutout") return "Sem fundo";
  if (artifact.role === "normal-map") return "Normal";
  if (artifact.role === "preview") return "Prévia";
  if (artifact.role === "lod") return "LOD";
  if (artifact.role === "model") return "Modelo";
  if (artifact.type === "image") return `Variação ${index + 1}`;
  if (artifact.type === "audio") return "Áudio";
  if (artifact.type === "model") return "Modelo";
  return "Arquivo";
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
  return (
    <div className="artifact-gallery artifact-gallery-dock" role="listbox" aria-label="Assets do job">
      {artifacts.map((artifact, index) => {
        const selected = artifact.url === selectedUrl;
        const texture = isTextureLike(artifact, job);
        const label = roleLabel(artifact, index);
        return (
          <button
            key={artifact.url}
            type="button"
            role="option"
            aria-selected={selected}
            className={`artifact-tile${selected ? " active" : ""}${texture ? " texture" : ""}`}
            title={`${assetName(artifact)} · ${label}`}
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
                    <IconCube size={22} />
                  </span>
                )
              ) : artifact.type === "audio" ? (
                <span className="artifact-tile-fallback audio">
                  <IconWave size={20} />
                  <span className="artifact-mini-wave" aria-hidden="true">
                    {Array.from({ length: 9 }, (_, bar) => (
                      <i key={bar} style={{ height: `${22 + ((bar * 17 + index * 9) % 52)}%` }} />
                    ))}
                  </span>
                </span>
              ) : (
                <span className="artifact-tile-fallback">
                  <IconFile size={20} />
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
