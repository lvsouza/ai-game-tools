import type { ReactNode } from "react";
import { useWorkspace } from "../../state/store";
import { LazyModel3DViewer } from "../Model3DViewerLazy";
import { ElapsedTime } from "../ElapsedTime";
import { JobProgressBar } from "../JobProgressBar";
import type { JobProgress } from "../../types";

export type LoadingPresetId =
  | "audio-speak"
  | "audio-music"
  | "audio-effect"
  | "image-create"
  | "image-edit"
  | "model-create"
  | "model-shape"
  | "model-texture"
  | "mesh-cleanup"
  | "mesh-lod"
  | "rig"
  | "animation"
  | "file";

export interface LoadingInputs {
  imageUrl?: string;
  modelUrl?: string;
  audioUrl?: string;
  secondaryImageUrl?: string;
}

export function loadingPresetFor(toolId: string | null | undefined): LoadingPresetId {
  switch (toolId) {
    case "audio.speak":
      return "audio-speak";
    case "audio.music":
      return "audio-music";
    case "audio.effect":
    case "audio.editor":
      return "audio-effect";
    case "image.create":
      return "image-create";
    case "image.edit":
    case "model3d.background":
      return "image-edit";
    case "model3d.create":
      return "model-create";
    case "model3d.shape":
      return "model-shape";
    case "model3d.texture":
      return "model-texture";
    case "mesh.cleanup":
    case "mesh.retopo":
    case "mesh.postprocess":
      return "mesh-cleanup";
    case "mesh.lod":
      return "mesh-lod";
    case "rig.create":
    case "rig.manual":
      return "rig";
    case "animation.create":
    case "animation.retarget":
    case "animation.ardy":
      return "animation";
    default:
      return "file";
  }
}

interface AssetLoadingStageProps {
  toolId?: string | null;
  label?: string;
  message?: string;
  status: "queued" | "running";
  inputs?: LoadingInputs;
  compact?: boolean;
  started?: string | number | null;
  progress?: JobProgress | null;
}

const WAVE_HEIGHTS = Array.from({ length: 44 }, (_, index) => {
  const wave = Math.sin(index * 0.55) * 0.32 + Math.cos(index * 1.31) * 0.18 + 0.5;
  return Math.max(12, Math.min(96, Math.round(wave * 100)));
});

function WaveformSkeleton({ variant }: { variant: "speak" | "effect" | "music" }) {
  return (
    <div className={`loading-waveform loading-waveform-${variant}`} aria-hidden="true">
      <div className="loading-wave-bars">
        {WAVE_HEIGHTS.map((height, index) => (
          <span
            key={index}
            style={{
              height: `${height}%`,
              animationDelay: `${(index % 9) * 0.07}s`,
            }}
          />
        ))}
      </div>
    </div>
  );
}

function ModelPlaceholder() {
  return (
    <div className="loading-3d" aria-hidden="true">
      <div className="loading-3d-grid" />
      <div className="loading-3d-orbit" />
      <div className="loading-3d-shape">
        <span className="loading-3d-face front" />
        <span className="loading-3d-face back" />
        <span className="loading-3d-face left" />
        <span className="loading-3d-face right" />
        <span className="loading-3d-face top" />
        <span className="loading-3d-face bottom" />
        <span className="loading-3d-vertex v1" />
        <span className="loading-3d-vertex v2" />
        <span className="loading-3d-vertex v3" />
        <span className="loading-3d-vertex v4" />
      </div>
      <div className="loading-scan-plane" />
    </div>
  );
}

function RigOverlay() {
  return (
    <svg className="loading-rig-skeleton" viewBox="0 0 300 360" aria-hidden="true">
      <circle cx="150" cy="58" r="24" />
      <path d="M150 82 L150 196" />
      <path d="M150 106 L92 144 L64 208" />
      <path d="M150 106 L208 144 L236 208" />
      <path d="M150 196 L112 282 L102 336" />
      <path d="M150 196 L188 282 L198 336" />
      {[
        [150, 58],
        [150, 106],
        [150, 196],
        [92, 144],
        [64, 208],
        [208, 144],
        [236, 208],
        [112, 282],
        [102, 336],
        [188, 282],
        [198, 336],
      ].map(([cx, cy], index) => (
        <circle key={index} cx={cx} cy={cy} r="5" className="loading-joint" />
      ))}
    </svg>
  );
}

export function AssetLoadingStage({
  toolId,
  label,
  message,
  status,
  inputs,
  compact,
  started,
  progress,
}: AssetLoadingStageProps) {
  const { t } = useWorkspace();
  const preset = loadingPresetFor(toolId);
  const queued = status === "queued";
  const statusText = message || (queued ? t("Waiting in queue") : t("Processing…"));
  const modelInput = inputs?.modelUrl ? (
    <div className="loading-embedded-model">
      <LazyModel3DViewer url={inputs.modelUrl} name={label || t("Model")} chromeless />
    </div>
  ) : null;

  let visual: ReactNode = null;
  switch (preset) {
    case "audio-speak":
      visual = <WaveformSkeleton variant="speak" />;
      break;
    case "audio-music":
      visual = <WaveformSkeleton variant="music" />;
      break;
    case "audio-effect":
      visual = <WaveformSkeleton variant="effect" />;
      break;
    case "image-create":
      visual = (
        <div className="loading-image-create" aria-hidden="true">
          <div className="loading-image-blob blob-a" />
          <div className="loading-image-blob blob-b" />
          <div className="loading-image-blob blob-c" />
          <div className="loading-image-sharpen" />
          <div className="loading-image-grid" />
        </div>
      );
      break;
    case "image-edit":
      visual = (
        <div className="loading-image-edit" aria-hidden="true">
          <div className="loading-image-edit-media">
            <div className="loading-edit-fallback" />
            {inputs?.imageUrl && (
              <>
                <img
                  className="loading-edit-before"
                  src={inputs.imageUrl}
                  alt=""
                  draggable={false}
                  onError={(event) => {
                    event.currentTarget.style.opacity = "0";
                  }}
                />
                <img
                  className="loading-edit-after"
                  src={inputs.imageUrl}
                  alt=""
                  draggable={false}
                  onError={(event) => {
                    event.currentTarget.style.opacity = "0";
                  }}
                />
              </>
            )}
            <span className="loading-edit-scan" />
          </div>
          <span className="loading-edit-label before">{t("Original")}</span>
          <span className="loading-edit-label after">{t("Editing")}</span>
        </div>
      );
      break;
    case "model-create":
      visual = (
        <div className="loading-model-stage">
          <ModelPlaceholder />
        </div>
      );
      break;
    case "model-shape":
      visual = (
        <div className="loading-model-stage loading-shape-stage">
          {inputs?.imageUrl && (
            <img
              className="loading-shape-ref"
              src={inputs.imageUrl}
              alt=""
              draggable={false}
              onError={(event) => {
                event.currentTarget.style.display = "none";
              }}
            />
          )}
          <ModelPlaceholder />
        </div>
      );
      break;
    case "model-texture":
      visual = inputs?.modelUrl ? (
        <div className="loading-model-stage has-model">
          {modelInput}
          <span className="loading-texture-sweep" />
        </div>
      ) : inputs?.imageUrl ? (
        <div className="loading-texture-image">
          <img
            src={inputs.imageUrl}
            alt=""
            draggable={false}
            onError={(event) => {
              event.currentTarget.style.display = "none";
            }}
          />
          <span className="loading-texture-sweep" />
        </div>
      ) : (
        <div className="loading-texture-checker">
          <span className="loading-texture-sweep" />
        </div>
      );
      break;
    case "mesh-cleanup":
      visual = (
        <div className={`loading-model-stage${inputs?.modelUrl ? " has-model" : ""}`}>
          {inputs?.modelUrl ? modelInput : <ModelPlaceholder />}
          <span className="loading-mesh-scan" />
        </div>
      );
      break;
    case "mesh-lod":
      visual = (
        <div className={`loading-model-stage loading-lod-stage${inputs?.modelUrl ? " has-model" : ""}`}>
          {inputs?.modelUrl ? modelInput : <ModelPlaceholder />}
          <span className="loading-lod-ring ring-1" />
          <span className="loading-lod-ring ring-2" />
          <span className="loading-lod-ring ring-3" />
        </div>
      );
      break;
    case "rig":
      visual = (
        <div className={`loading-model-stage loading-rig-stage${inputs?.modelUrl ? " has-model" : ""}`}>
          {inputs?.modelUrl ? modelInput : <ModelPlaceholder />}
          <RigOverlay />
          <span className="loading-weight-scan" />
        </div>
      );
      break;
    case "animation":
      visual = (
        <div className={`loading-model-stage loading-animation-stage${inputs?.modelUrl ? " has-model" : ""}`}>
          {inputs?.modelUrl ? modelInput : <ModelPlaceholder />}
          <RigOverlay />
          <span className="loading-animation-ghost" />
          <div className="loading-mini-timeline" aria-hidden="true">
            <span className="play-dot" />
            <span className="track" />
            <span className="playhead" />
          </div>
        </div>
      );
      break;
    default:
      visual = (
        <div className="loading-file" aria-hidden="true">
          <span className="loading-file-icon" />
          <span className="loading-file-line" />
          <span className="loading-file-line short" />
        </div>
      );
  }

  return (
    <div
      className={`asset-loading${compact ? " compact" : ""}${queued ? " queued" : " running"}`}
      data-preset={preset}
      role="status"
      aria-live="polite"
    >
      <div className="asset-loading-visual">{visual}</div>
      <div className="asset-loading-copy">
        <span className="asset-loading-eyebrow">
          {queued ? t("In queue") : t("Generating")} · {label || "Preview"}
        </span>
        <strong>{statusText}</strong>
        {!queued && progress && <JobProgressBar progress={progress} />}
        {!queued && started && <ElapsedTime started={started} className="asset-loading-time" />}
      </div>
    </div>
  );
}
