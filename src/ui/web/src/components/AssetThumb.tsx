import { Box, File, Music } from "lucide-react";
import { assetName } from "../tools/shared";
import type { Artifact } from "../types";

interface ArtifactThumbProps {
  artifact: Artifact;
  thumbnailUrl?: string | null;
  iconSize?: number;
}

/** Shared thumbnail for images, models (backend thumbnail) and other assets. */
export function ArtifactThumb({ artifact, thumbnailUrl, iconSize = 20 }: ArtifactThumbProps) {
  if (artifact.type === "image") {
    return <img src={artifact.url} alt={assetName(artifact)} loading="lazy" draggable={false} />;
  }
  if (artifact.type === "model") {
    if (thumbnailUrl) {
      return (
        <span
          className="model-thumb"
          style={{ backgroundImage: `url("${thumbnailUrl}")` }}
          role="img"
          aria-label={assetName(artifact)}
        />
      );
    }
    return <Box size={iconSize} />;
  }
  if (artifact.type === "audio") return <Music size={iconSize} />;
  return <File size={iconSize} />;
}
