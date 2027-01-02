import { useEffect, type ReactNode } from "react";
import { formatSize } from "../api/client";
import { CopyPlus, Download, Eye, X } from "lucide-react";
import { useWorkspace } from "../state/store";
import { assetName } from "../tools/shared";
import type { Artifact } from "../types";

interface ImageStageProps {
  url?: string | null;
  alt: string;
  live?: boolean;
  onClick?: () => void;
  children?: ReactNode;
}

/** Shared standard image previewer used by final artifacts and live previews. */
export function ImageStage({ url, alt, live, onClick, children }: ImageStageProps) {
  return (
    <div className={`image-stage${live ? " is-live" : ""}`}>
      {url && (
        <img
          className="main-img"
          src={url}
          alt={alt}
          loading={live ? "eager" : "lazy"}
          draggable={false}
          onClick={onClick}
        />
      )}
      {children}
    </div>
  );
}

interface ImageArtifactProps {
  artifact: Artifact;
  /** Called when the user asks to reuse this image in another tool. */
  onUseAsReference?: (artifact: Artifact) => void;
}

/** Single image with hover actions: view (lightbox), download, reuse. */
export function ImageArtifact({ artifact, onUseAsReference }: ImageArtifactProps) {
  const { openLightbox, t } = useWorkspace();
  return (
    <ImageStage
      url={artifact.url}
      alt={assetName(artifact)}
      onClick={() => openLightbox(artifact.url, assetName(artifact))}
    >
      <div className="image-hover-actions">
        <button
          type="button"
          className="icon-btn"
          title={t("View enlarged")}
          onClick={() => openLightbox(artifact.url, assetName(artifact))}
        >
          <Eye size={15} />
        </button>
        {onUseAsReference && (
          <button
            type="button"
            className="icon-btn"
            title={t("Use as reference in another tool")}
            onClick={() => onUseAsReference(artifact)}
          >
            <CopyPlus size={15} />
          </button>
        )}
        <a
          className="icon-btn"
          href={`${artifact.url}?download=1`}
          download
          title={t("Download ({size})", { size: formatSize(artifact.size) })}
        >
          <Download size={15} />
        </a>
      </div>
    </ImageStage>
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
          <Download size={16} />
        </a>
        <button type="button" className="icon-btn" title={t("Close (Esc)")} onClick={closeLightbox}>
          <X size={16} />
        </button>
      </div>
      <img src={lightbox.url} alt={lightbox.name} draggable={false} onClick={(event) => event.stopPropagation()} />
      <span className="lightbox-name">{lightbox.name}</span>
    </div>
  );
}
