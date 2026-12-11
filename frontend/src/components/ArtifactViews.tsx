import { useMemo, useState, type ReactNode } from "react";
import { api, formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import { AudioPlayer } from "./AudioPlayer";
import { Model3DViewer } from "./Model3DViewer";
import { IconDownload, IconReference } from "./icons";
import type { Artifact } from "../types";

/**
 * Reuses a generated artifact in another tool: downloads the blob and uploads
 * it to /api/upload (the only way the backend accepts file inputs).
 */
export function useArtifactAsReference() {
  const { setToolId, setFile, toast } = useWorkspace();

  return async (artifact: Artifact, targetToolId: string, fieldName: string) => {
    try {
      toast("Preparando referência…", "info");
      const response = await fetch(artifact.url);
      const blob = await response.blob();
      const upload = await api.upload(blob, artifact.name);
      const blobUrl = URL.createObjectURL(blob);
      setFile(targetToolId, fieldName, {
        path: upload.path,
        name: upload.name,
        size: upload.size,
        blobUrl,
      });
      setToolId(targetToolId);
      toast("Arquivo enviado como referência.", "ok");
    } catch (error) {
      toast(
        `Falha ao preparar referência: ${error instanceof Error ? error.message : error}`,
        "error"
      );
    }
  };
}

interface ReferenceAction {
  label: string;
  run: (artifact: Artifact) => void;
}

interface ImageResultViewProps {
  artifacts: Artifact[];
  /** Contextual "reuse" actions shown over the main image. */
  referenceActions?: ReferenceAction[];
}

/** Large stage + gallery for multi-image jobs (batch > 1). */
export function ImageResultView({ artifacts, referenceActions }: ImageResultViewProps) {
  const images = useMemo(() => artifacts.filter((item) => item.type === "image"), [artifacts]);
  const others = artifacts.filter((item) => item.type !== "image");
  const [index, setIndex] = useState(0);
  const selected = Math.min(index, Math.max(images.length - 1, 0));

  return (
    <div className="audio-list">
      {images.length === 0 && <FallbackArtifacts artifacts={artifacts} />}
      {images.length > 0 && (
        <SingleImage
          artifact={images[selected]}
          referenceActions={referenceActions}
        />
      )}
      {images.length > 1 && (
        <div className="gallery-grid">
          {images.map((artifact, position) => (
            <button
              key={artifact.url}
              type="button"
              className={`gallery-thumb${position === selected ? " active" : ""}`}
              onClick={() => setIndex(position)}
            >
              <img src={artifact.url} alt={artifact.name} loading="lazy" />
              <span className="idx">{position + 1}</span>
            </button>
          ))}
        </div>
      )}
      {others.length > 0 && <FallbackArtifacts artifacts={others} />}
    </div>
  );
}

interface SingleImageProps {
  artifact: Artifact;
  referenceActions?: ReferenceAction[];
}

function SingleImage({ artifact, referenceActions }: SingleImageProps) {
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
        {(referenceActions || []).map((action) => (
          <button
            key={action.label}
            type="button"
            className="icon-btn"
            title={action.label}
            onClick={() => action.run(artifact)}
          >
            <IconReference size={15} />
          </button>
        ))}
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

/** Non-image artifacts rendered as rows (viewers/downloads). */
export function FallbackArtifacts({ artifacts, skeleton }: { artifacts: Artifact[]; skeleton?: boolean }) {
  return (
    <div className="audio-list">
      {artifacts.map((artifact) => {
        if (artifact.type === "audio") return <AudioPlayer key={artifact.url} artifact={artifact} />;
        if (artifact.type === "model") {
          return (
            <div key={artifact.url} className="audio-list">
              <Model3DViewer url={artifact.url} name={artifact.name} skeleton={skeleton} />
              <a className="btn subtle small" href={`${artifact.url}?download=1`}>
                <IconDownload size={14} /> Baixar {artifact.name} ({formatSize(artifact.size)})
              </a>
            </div>
          );
        }
        return (
          <a
            key={artifact.url}
            className="btn subtle small"
            href={`${artifact.url}?download=1`}
            style={{ alignSelf: "flex-start" }}
          >
            <IconDownload size={14} /> {artifact.name} ({formatSize(artifact.size)})
          </a>
        );
      })}
    </div>
  );
}

export function Row({ children }: { children: ReactNode }) {
  return <div style={{ display: "flex", alignItems: "center", gap: 8 }}>{children}</div>;
}
