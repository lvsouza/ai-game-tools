import { IconCube, IconFile, IconMusic } from "./icons";
import type { Artifact } from "../types";

interface ArtifactThumbProps {
  artifact: Artifact;
  thumbnailUrl?: string | null;
  iconSize?: number;
}

/** Miniatura compartilhada para imagens, modelos (thumbnail do backend) e demais assets. */
export function ArtifactThumb({ artifact, thumbnailUrl, iconSize = 20 }: ArtifactThumbProps) {
  if (artifact.type === "image") {
    return <img src={artifact.url} alt={artifact.name} loading="lazy" draggable={false} />;
  }
  if (artifact.type === "model") {
    if (thumbnailUrl) {
      return (
        <span
          className="model-thumb"
          style={{ backgroundImage: `url("${thumbnailUrl}")` }}
          role="img"
          aria-label={artifact.name}
        />
      );
    }
    return <IconCube size={iconSize} />;
  }
  if (artifact.type === "audio") return <IconMusic size={iconSize} />;
  return <IconFile size={iconSize} />;
}
