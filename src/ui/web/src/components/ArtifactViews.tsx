import { useEffect, useMemo, useState } from "react";
import { api, formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import { useRemoveBackground } from "../hooks/useRemoveBackground";
import { imageHasTransparency } from "../utils/image";
import { AudioPlayer } from "./AudioPlayer";
import { LazyModel3DViewer } from "./Model3DViewerLazy";
import { IconDownload, IconReference, IconCube, IconWand, IconMusic, IconAnimation, IconCutout } from "./icons";
import type { ComponentType } from "react";
import { assetName } from "../tools/shared";
import type { Artifact, JobSnapshot } from "../types";

/**
 * Reuses a generated artifact in another tool: downloads the blob and uploads
 * it to /api/upload (the only way the backend accepts file inputs).
 */
export function useArtifactAsReference() {
  const { config, setToolId, setFile, setValue, toast } = useWorkspace();
  const removeBackground = useRemoveBackground();

  return async (artifact: Artifact, targetToolId: string, fieldName: string, label?: string) => {
    try {
      toast("Preparando referência…", "info");
      const response = await fetch(artifact.url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();
      const upload = await api.upload(blob, artifact.name);
      const blobUrl = URL.createObjectURL(blob);
      const targetField = config?.tools?.[targetToolId]?.fields?.find(
        (field) => field.name === fieldName
      );
      const applyFlags = (processed: boolean) => {
        for (const flag of targetField?.preprocess_flags || []) {
          setValue(targetToolId, flag, processed);
        }
      };

      if (targetField?.remove_bg) {
        if (await imageHasTransparency(blob)) {
          setFile(targetToolId, fieldName, {
            path: upload.path,
            name: upload.name,
            size: upload.size,
            blobUrl,
          });
          applyFlags(true);
          toast("A imagem já está sem fundo.", "info");
        } else {
          toast("Removendo fundo…", "info");
          try {
            const { upload: processed, artifact: cutout } = await removeBackground(upload);
            setFile(targetToolId, fieldName, {
              path: processed.path,
              name: processed.name,
              size: processed.size,
              blobUrl: cutout.url,
              thumbnailUrl: cutout.url,
            });
            applyFlags(true);
          } catch (error) {
            setFile(targetToolId, fieldName, {
              path: upload.path,
              name: upload.name,
              size: upload.size,
              blobUrl,
            });
            applyFlags(false);
            toast(
              `Não foi possível remover o fundo: ${
                error instanceof Error ? error.message : error
              }. Usando a imagem original.`,
              "error"
            );
          }
        }
      } else {
        setFile(targetToolId, fieldName, {
          path: upload.path,
          name: upload.name,
          size: upload.size,
          blobUrl,
        });
      }
      setToolId(targetToolId);
      toast(label || "Arquivo enviado como referência.", "ok");
    } catch (error) {
      toast(
        `Falha ao preparar referência: ${error instanceof Error ? error.message : error}`,
        "error"
      );
    }
  };
}

export interface ArtifactAction {
  id: string;
  label: string;
  icon: ComponentType<{ size?: number }>;
  run: () => void;
}

/**
 * Ações de integração entre ferramentas, filtradas pela origem do artifact:
 * imagens alimentam edição/3D, GLB do 3D vai para o Rig, áudio vira
 * referência musical. Outputs "endpoint" (rig, música) só oferecem download —
 * feito pelo chamador. As ações sempre aparecem (o usuário pode estar na
 * ferramenta alvo e querer encadear mesmo assim).
 */
export function useArtifactActions(
  artifact: Artifact | null,
  sourceToolId: string | null,
  sourceJob?: JobSnapshot | null
): ArtifactAction[] {
  const sendAsReference = useArtifactAsReference();
  const { toolId, setToolId, setValue, setFile, toast, isToolReady } = useWorkspace();

  return useMemo(() => {
    if (!artifact) return [];
    const actions: ArtifactAction[] = [];
    const chain = (targetToolId: string, fieldName: string, label: string, icon: ComponentType<{ size?: number }>, id: string) => {
      if (!isToolReady(targetToolId)) return;
      actions.push({
        id,
        label,
        icon,
        run: () => void sendAsReference(artifact, targetToolId, fieldName, label),
      });
    };

    if (artifact.type === "image") {
      chain(
        "image.edit",
        "ref_image",
        toolId === "image.edit" ? "Continuar editando a partir deste" : "Editar esta imagem",
        IconWand,
        "edit"
      );
      chain("model3d.background", "image", "Remover fundo", IconCutout, "removeBg");
      chain("model3d.shape", "image", "Imagem para Shape 3D", IconCube, "to3d");
    } else if (artifact.type === "model") {
      const storedSource = sourceJob?.values?.source_job;
      const parentId = storedSource ? String(storedSource) : null;
      const isShape = sourceToolId === "model3d.shape";
      const canNativeTexture =
        isShape ||
        (sourceToolId === "model3d.texture" &&
          String(sourceJob?.values?.texture_mode || "") === "shape" &&
          !!parentId);
      if (canNativeTexture && sourceJob && isToolReady("model3d.texture")) {
        actions.push({
          id: "texture",
          label: isShape ? "Texturizar shape" : "Regerar textura",
          icon: IconWand,
          run: () => {
            setToolId("model3d.texture");
            setValue("model3d.texture", "texture_mode", "shape");
            setValue(
              "model3d.texture",
              "source_job",
              isShape ? sourceJob.id : parentId || sourceJob.id
            );
            setFile("model3d.texture", "mesh", null);
            toast("Ajuste a seed e clique em Gerar.", "info");
          },
        });
      }
      const meshSources = [
        "model3d.create",
        "model3d.shape",
        "model3d.texture",
        "mesh.cleanup",
        "mesh.lod",
        "animation.retarget",
        "animation.create",
        "rig.manual",
      ];
      if (sourceToolId && meshSources.includes(sourceToolId)) {
        // Pós-processamento no rodapé do viewport, junto de Rigar/Animar.
        chain("mesh.cleanup", "mesh", "Deixar watertight", IconCube, "toCleanup");
        chain("mesh.lod", "mesh", "Gerar LODs", IconWand, "toLod");
      }
      if (
        sourceToolId === "model3d.create" ||
        sourceToolId === "model3d.shape" ||
        sourceToolId === "model3d.texture" ||
        sourceToolId === "mesh.cleanup" ||
        sourceToolId === "mesh.lod" ||
        sourceToolId === "animation.retarget" ||
        sourceToolId === "animation.create"
      ) {
        // GLB cru do TRELLIS: pode ser rigado. GLB do Rig já é o entregável.
        chain("rig.create", "input", "Rigar esta malha", IconReference, "toRig");
      }
      if (sourceToolId === "rig.create" || sourceToolId === "rig.manual") {
        chain("animation.create", "target", "Animar este modelo", IconAnimation, "toAnimation");
      }
      if (sourceToolId === "animation.create") {
        chain(
          "animation.create",
          "target",
          toolId === "animation.create" ? "Continuar com este modelo" : "Adicionar mais animações",
          IconAnimation,
          "moreAnimations"
        );
      }
    } else if (artifact.type === "audio" && (sourceToolId === "audio.speak" || sourceToolId === "audio.effect")) {
      chain("audio.music", "reference_audio", "Usar como referência musical", IconMusic, "toMusic");
    }
    return actions;
  }, [artifact, sourceToolId, sourceJob, toolId, isToolReady, sendAsReference, setToolId, setValue, setFile, toast]);
}

interface ReferenceAction {
  label: string;
  run: (artifact: Artifact) => void;
}

interface ImageResultViewProps {
  artifacts: Artifact[];
  /** Contextual "reuse" actions shown over the main image. */
  referenceActions?: ReferenceAction[];
  selectedUrl?: string;
}

/** Large stage + gallery for multi-image jobs (batch > 1). */
export function ImageResultView({
  artifacts,
  referenceActions,
  selectedUrl,
}: ImageResultViewProps) {
  const images = useMemo(() => artifacts.filter((item) => item.type === "image"), [artifacts]);
  const others = artifacts.filter((item) => item.type !== "image");
  const [index, setIndex] = useState(0);
  const selected = Math.min(index, Math.max(images.length - 1, 0));

  useEffect(() => {
    if (!selectedUrl) return;
    const next = images.findIndex((item) => item.url === selectedUrl);
    if (next >= 0) setIndex(next);
  }, [images, selectedUrl]);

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
              <img src={artifact.url} alt={assetName(artifact)} loading="lazy" draggable={false} />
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
        alt={assetName(artifact)}
        loading="lazy"
        draggable={false}
        onClick={() => openLightbox(artifact.url, assetName(artifact))}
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
export function FallbackArtifacts({ artifacts }: { artifacts: Artifact[] }) {
  return (
    <div className="audio-list">
      {artifacts.map((artifact) => {
        if (artifact.type === "audio") return <AudioPlayer key={artifact.url} artifact={artifact} />;
        if (artifact.type === "model") {
          return (
            <div key={artifact.url} className="audio-list">
              <LazyModel3DViewer url={artifact.url} name={assetName(artifact)} />
              <a className="btn subtle small" href={`${artifact.url}?download=1`}>
                <IconDownload size={14} /> Baixar {assetName(artifact)} ({formatSize(artifact.size)})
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
            <IconDownload size={14} /> {assetName(artifact)} ({formatSize(artifact.size)})
          </a>
        );
      })}
    </div>
  );
}
