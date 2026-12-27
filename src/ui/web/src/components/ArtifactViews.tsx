import { useEffect, useMemo, useState } from "react";
import { api, formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import { useRemoveBackground } from "../hooks/useRemoveBackground";
import { imageHasTransparency } from "../utils/image";
import { AudioPlayer } from "./AudioPlayer";
import { LazyModel3DViewer } from "./Model3DViewerLazy";
import { Bone, Box, CopyPlus, Download, Footprints, Music, PersonStanding, Scissors, WandSparkles, Wrench } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { assetName } from "../tools/shared";
import type { Artifact, JobSnapshot, UploadResult } from "../types";
import { artifactSupportsField, jobIdFromArtifactUrl } from "../utils/assetDrag";

/**
 * Reuses a generated artifact in another tool. When the artifact belongs to a
 * known job, the original file is attached by reference (no copy into
 * uploads); otherwise the blob is downloaded and sent through /api/upload.
 */
export function useArtifactAsReference() {
  const { config, setToolId, setFile, setValue, toast, t } = useWorkspace();
  const removeBackground = useRemoveBackground();

  return async (
    artifact: Artifact,
    targetToolId: string,
    fieldName: string,
    label?: string,
    sourceJobId?: string
  ) => {
    try {
      toast(t("Preparing reference…"), "info");
      const jobId = sourceJobId || jobIdFromArtifactUrl(artifact.url);
      const targetField = config?.tools?.[targetToolId]?.fields?.find(
        (field) => field.name === fieldName
      );
      let upload: UploadResult;
      let blobUrl: string;
      let detectionSource: Blob | string;
      if (jobId) {
        upload = await api.attachAsset({
          job_id: jobId,
          artifact: artifact.name,
          target_tool: targetToolId,
          target_field: fieldName,
        });
        blobUrl = artifact.url;
        detectionSource = artifact.url;
      } else {
        const response = await fetch(artifact.url);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const blob = await response.blob();
        upload = await api.upload(blob, artifact.name, {
          toolId: targetToolId,
          fieldName,
        });
        blobUrl = URL.createObjectURL(blob);
        detectionSource = blob;
      }
      const applyFlags = (processed: boolean) => {
        for (const flag of targetField?.preprocess_flags || []) {
          setValue(targetToolId, flag, processed);
        }
      };

      if (targetField?.remove_bg) {
        if (await imageHasTransparency(detectionSource)) {
          setFile(targetToolId, fieldName, {
            path: upload.path,
            name: upload.name,
            size: upload.size,
            blobUrl,
            analysis: upload.analysis,
          });
          applyFlags(true);
          toast(t("The image already has no background."), "info");
        } else {
          toast(t("Removing background…"), "info");
          try {
            const { upload: processed, artifact: cutout } = await removeBackground(upload);
            setFile(targetToolId, fieldName, {
              path: processed.path,
              name: processed.name,
              size: processed.size,
              blobUrl: cutout.url,
              thumbnailUrl: cutout.url,
              analysis: processed.analysis,
            });
            applyFlags(true);
          } catch (error) {
            setFile(targetToolId, fieldName, {
              path: upload.path,
              name: upload.name,
              size: upload.size,
              blobUrl,
              analysis: upload.analysis,
            });
            applyFlags(false);
            toast(
              t("Could not remove the background: {error}. Using the original image.", {
                error: error instanceof Error ? error.message : String(error),
              }),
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
          analysis: upload.analysis,
        });
      }
      setToolId(targetToolId);
      toast(label || t("File uploaded as reference."), "ok");
    } catch (error) {
      toast(
        t("Failed to prepare reference: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    }
  };
}

export interface ArtifactAction {
  id: string;
  label: string;
  icon: LucideIcon;
  run: () => void;
}

/**
 * Cross-tool integration actions, filtered by artifact origin: images feed
 * editing/3D, 3D GLB goes to Rig, audio becomes a music reference. "endpoint"
 * outputs (rig, music) only offer download - handled by the caller. The actions
 * always appear (the user may be in the target tool and want to chain anyway).
 */
export function useArtifactActions(
  artifact: Artifact | null,
  sourceToolId: string | null,
  sourceJob?: JobSnapshot | null
): ArtifactAction[] {
  const sendAsReference = useArtifactAsReference();
  const { config, toolId, setToolId, setValue, setFile, toast, isToolReady, t, openArdyEditorJob } =
    useWorkspace();

  return useMemo(() => {
    if (!artifact) return [];
    const actions: ArtifactAction[] = [];
    const targetFieldFor = (targetToolId: string, fieldName: string) =>
      config?.tools?.[targetToolId]?.fields?.find((field) => field.name === fieldName) || null;
    const chain = (targetToolId: string, fieldName: string, label: string, icon: LucideIcon, id: string) => {
      if (!isToolReady(targetToolId)) return;
      if (!artifactSupportsField(artifact, targetFieldFor(targetToolId, fieldName))) return;
      actions.push({
        id,
        label,
        icon,
        run: () => void sendAsReference(artifact, targetToolId, fieldName, label, sourceJob?.id),
      });
    };

    if (artifact.type === "image") {
      chain(
        "image.edit",
        "ref_image",
        toolId === "image.edit"
          ? t("Keep editing from this one")
          : t("Edit this image"),
        WandSparkles,
        "edit"
      );
      chain("model3d.background", "image", t("Remove background"), Scissors, "removeBg");
      chain("model3d.shape", "image", t("Image to 3D Shape"), Box, "to3d");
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
          label: isShape ? t("Texture shape") : t("Regenerate texture"),
          icon: WandSparkles,
          run: () => {
            setToolId("model3d.texture");
            setValue("model3d.texture", "texture_mode", "shape");
            setValue(
              "model3d.texture",
              "source_job",
              isShape ? sourceJob.id : parentId || sourceJob.id
            );
            setFile("model3d.texture", "mesh", null);
            toast(t("Adjust the seed and click Generate."), "info");
          },
        });
      }
      const meshSources = [
        "model3d.create",
        "model3d.shape",
        "model3d.texture",
        "mesh.cleanup",
        "mesh.retopo",
        "mesh.postprocess",
        "mesh.lod",
        "animation.retarget",
        "animation.create",
        "rig.manual",
        "character.create",
      ];
      if (sourceToolId && meshSources.includes(sourceToolId)) {
        // Post-processing in the viewport footer, next to Rig/Animate.
        chain("mesh.cleanup", "mesh", t("Clean mesh"), Box, "toCleanup");
        chain("mesh.retopo", "mesh", t("Retopologize"), WandSparkles, "toRetopo");
        chain("mesh.postprocess", "mesh", t("Repair mesh"), Wrench, "toRepair");
        chain("mesh.lod", "mesh", t("Generate LODs"), WandSparkles, "toLod");
      }
      if (
        sourceJob &&
        (sourceToolId === "mesh.postprocess" || sourceToolId === "mesh.retopo") &&
        isToolReady("model3d.texture")
      ) {
        actions.push({
          id: "texture-mesh",
          label: t("Texture this mesh"),
          icon: WandSparkles,
          run: () => {
            setValue("model3d.texture", "texture_mode", "mesh");
            setValue("model3d.texture", "reference_job", sourceJob.id);
            void sendAsReference(
              artifact,
              "model3d.texture",
              "mesh",
              t("Texture this mesh"),
              sourceJob.id
            );
          },
        });
      }
      if (
        sourceToolId === "model3d.create" ||
        sourceToolId === "model3d.shape" ||
        sourceToolId === "model3d.texture" ||
        sourceToolId === "mesh.cleanup" ||
        sourceToolId === "mesh.retopo" ||
        sourceToolId === "mesh.postprocess" ||
        sourceToolId === "mesh.lod" ||
        sourceToolId === "animation.retarget" ||
        sourceToolId === "animation.create"
      ) {
        // Raw TRELLIS GLB: can be rigged. Rig GLB is already the deliverable.
        chain("rig.create", "input", t("Rig this mesh"), Bone, "toRig");
      }
      if (sourceToolId === "rig.create" || sourceToolId === "rig.manual") {
        chain("animation.create", "target", t("Animate this model"), PersonStanding, "toAnimation");
        chain("animation.ardy", "target", t("Animate with ARDY"), Footprints, "toArdy");
      }
      if (sourceToolId === "animation.ardy") {
        const isEditorJob = Boolean(
          sourceJob &&
            (sourceJob.ardy_editor || (sourceJob.variation_count || 0) > 0)
        );
        if (
          isEditorJob &&
          sourceJob &&
          isToolReady("animation.ardy") &&
          artifactSupportsField(artifact, targetFieldFor("animation.ardy", "target"))
        ) {
          actions.push({
            id: "openArdyEditor",
            label: t("Open in editor"),
            icon: Footprints,
            run: () => void openArdyEditorJob(sourceJob.id),
          });
        } else if (artifactSupportsField(artifact, targetFieldFor("animation.ardy", "target"))) {
          chain(
            "animation.ardy",
            "target",
            t("Continue with this model"),
            Footprints,
            "moreArdy"
          );
        }
      }
      if (sourceToolId === "animation.create") {
        chain(
          "animation.create",
          "target",
          toolId === "animation.create"
            ? t("Continue with this model")
            : t("Add more animations"),
          PersonStanding,
          "moreAnimations"
        );
      }
    } else if (artifact.type === "audio" && (sourceToolId === "audio.speak" || sourceToolId === "audio.effect")) {
      chain("audio.music", "reference_audio", t("Use as music reference"), Music, "toMusic");
    }
    return actions;
  }, [artifact, sourceToolId, sourceJob, toolId, isToolReady, sendAsReference, setToolId, setValue, setFile, toast, t, openArdyEditorJob, config]);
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
        {(referenceActions || []).map((action) => (
          <button
            key={action.label}
            type="button"
            className="icon-btn"
            title={action.label}
            onClick={() => action.run(artifact)}
          >
            <CopyPlus size={15} />
          </button>
        ))}
        <a
          className="icon-btn"
          href={`${artifact.url}?download=1`}
          download
          title={t("Download ({size})", { size: formatSize(artifact.size) })}
        >
          <Download size={15} />
        </a>
      </div>
    </div>
  );
}

/** Non-image artifacts rendered as rows (viewers/downloads). */
export function FallbackArtifacts({ artifacts }: { artifacts: Artifact[] }) {
  const { t } = useWorkspace();
  return (
    <div className="audio-list">
      {artifacts.map((artifact) => {
        if (artifact.type === "audio") return <AudioPlayer key={artifact.url} artifact={artifact} />;
        if (artifact.type === "model") {
          return (
            <div key={artifact.url} className="audio-list">
              <LazyModel3DViewer url={artifact.url} name={assetName(artifact)} />
              <a className="btn subtle small" href={`${artifact.url}?download=1`}>
                <Download size={14} /> {t("Download")} {assetName(artifact)} ({formatSize(artifact.size)})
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
            <Download size={14} /> {assetName(artifact)} ({formatSize(artifact.size)})
          </a>
        );
      })}
    </div>
  );
}
