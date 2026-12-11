import { useEffect } from "react";
import { formatSize } from "../api/client";
import { IconDownload, IconEye, IconReference, IconX } from "./icons";
import { useWorkspace } from "../state/store";
import type { Artifact } from "../types";

interface ImageArtifactProps {
  artifact: Artifact;
  /** Called when the user asks to reuse this image in another tool. */
  onUseAsReference?: (artifact: Artifact) => void;
}

/** Single image with hover actions: view (lightbox), download, reuse. */
export function ImageArtifact({ artifact, onUseAsReference }: ImageArtifactProps) {
  const { openLightbox } = useWorkspace();
  return (
    <div className="image-stage">
      <img
        className="main-img"
        src={artifact.url}
        alt={artifact.name}
        loading="lazy"
        onClick={() => openLightbox(artifact.url, artifact.name)}
      />
      <div className="image-hover-actions">
        <button
          type="button"
          className="icon-btn"
          title="Visualizar ampliado"
          onClick={() => openLightbox(artifact.url, artifact.name)}
        >
          <IconEye size={15} />
        </button>
        {onUseAsReference && (
          <button
            type="button"
            className="icon-btn"
            title="Usar como referência em outra ferramenta"
            onClick={() => onUseAsReference(artifact)}
          >
            <IconReference size={15} />
          </button>
        )}
        <a
          className="icon-btn"
          href={`${artifact.url}?download=1`}
          download
          title={`Baixar (${formatSize(artifact.size)})`}
        >
          <IconDownload size={15} />
        </a>
      </div>
    </div>
  );
}

/** Thumbnail used in galleries / strips. */
export function ImageThumb({
  artifact,
  active,
  label,
  onClick,
}: {
  artifact: Artifact;
  active?: boolean;
  label?: string;
  onClick?: () => void;
}) {
  return (
    <button type="button" className={`gallery-thumb${active ? " active" : ""}`} onClick={onClick}>
      <img src={artifact.url} alt={artifact.name} loading="lazy" />
      {label && <span className="idx">{label}</span>}
    </button>
  );
}

/** Maximized view with actions (rendered via store.lightbox). */
export function Lightbox() {
  const { lightbox, closeLightbox } = useWorkspace();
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
        <a className="icon-btn" href={`${lightbox.url}?download=1`} download title="Baixar">
          <IconDownload size={16} />
        </a>
        <button type="button" className="icon-btn" title="Fechar (Esc)" onClick={closeLightbox}>
          <IconX size={16} />
        </button>
      </div>
      <img src={lightbox.url} alt={lightbox.name} onClick={(event) => event.stopPropagation()} />
      <span className="lightbox-name">{lightbox.name}</span>
    </div>
  );
}
