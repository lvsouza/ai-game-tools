import { useEffect } from "react";
import { formatSize } from "../api/client";
import { IconDownload, IconEye, IconReference, IconX } from "./icons";
import { useWorkspace } from "../state/store";
import { assetName } from "../tools/shared";
import type { Artifact } from "../types";

interface ImageArtifactProps {
  artifact: Artifact;
  /** Called when the user asks to reuse this image in another tool. */
  onUseAsReference?: (artifact: Artifact) => void;
}

/** Single image with hover actions: view (lightbox), download, reuse. */
export function ImageArtifact({ artifact, onUseAsReference }: ImageArtifactProps) {
  const { openLightbox, t } = useWorkspace();
  return (
    <div className="image-stage">
      <img
        className="main-img"
        src={artifact.url}
        alt={assetName(artifact)}
        loading="lazy"
        draggable={false}
        onClick={() => openLightbox(artifact.url, assetName(artifact))}
      />
      <div className="image-hover-actions">
        <button
          type="button"
          className="icon-btn"
          title={t("View enlarged")}
          onClick={() => openLightbox(artifact.url, assetName(artifact))}
        >
          <IconEye size={15} />
        </button>
        {onUseAsReference && (
          <button
            type="button"
            className="icon-btn"
            title={t("Use as reference in another tool")}
            onClick={() => onUseAsReference(artifact)}
          >
            <IconReference size={15} />
          </button>
        )}
        <a
          className="icon-btn"
          href={`${artifact.url}?download=1`}
          download
          title={t("Download ({size})", { size: formatSize(artifact.size) })}
        >
          <IconDownload size={15} />
        </a>
      </div>
    </div>
  );
}

/** Maximized view with actions (rendered via store.lightbox). */
export function Lightbox() {
  const { lightbox, closeLightbox, t } = useWorkspace();
  useEffect(() => {
    if (!lightbox) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeLightbox();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightbox, closeLightbox]);
  if (!lightbox) return null;
  return (
    <div className="lightbox" onClick={closeLightbox}>
      <div className="lightbox-actions" onClick={(event) => event.stopPropagation()}>
        <a className="icon-btn" href={`${lightbox.url}?download=1`} download title={t("Download")}>
          <IconDownload size={16} />
        </a>
        <button type="button" className="icon-btn" title={t("Close (Esc)")} onClick={closeLightbox}>
          <IconX size={16} />
        </button>
      </div>
      <img src={lightbox.url} alt={lightbox.name} draggable={false} onClick={(event) => event.stopPropagation()} />
      <span className="lightbox-name">{lightbox.name}</span>
    </div>
  );
}
