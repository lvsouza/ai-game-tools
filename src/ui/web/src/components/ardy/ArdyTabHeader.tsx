import {
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  Pause,
  Pin,
  Play,
  Plus,
  Sparkles,
  Waypoints,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useWorkspace } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import {
  animationDurationFrames,
  animationIsBusy,
  animationTimelineEnd,
} from "../../ardy/timeline";
import type { ArdyAnimation } from "../../ardy/types";
import { useArdyStore } from "../../ardy/useArdy";

interface ArdyTabHeaderProps {
  animation: ArdyAnimation;
  waypointMode: boolean;
  onToggleWaypoint: () => void;
  onGenerate: (animationId: string) => void;
  submitting: boolean;
}

export function ArdyTabHeader({
  animation,
  waypointMode,
  onToggleWaypoint,
  onGenerate,
  submitting,
}: ArdyTabHeaderProps) {
  const snapshot = useArdyStore();
  const { getValue, t } = useWorkspace();
  const busy = animationIsBusy(animation) || submitting;
  const fps = snapshot.fps;
  const end = animationTimelineEnd(snapshot, animation);
  const hasText = animation.prompts.some((prompt) => prompt.text.trim().length > 0);
  const needsGeneration =
    hasText &&
    (!animation.clip ||
      animation.dirty ||
      animation.status === "dirty" ||
      animation.status === "error" ||
      animation.status === "canceled");
  const generateDisabled = busy || !needsGeneration;

  const statusText = (() => {
    if (animation.status === "queued") return t("queued");
    if (animation.status === "generating") return t("generating");
    if (animation.status === "error") return animation.error || t("error");
    if (animation.status === "canceled") return t("canceled");
    if (animation.dirty) return t("pending");
    if (animation.clip) return t("ready");
    return t("draft");
  })();

  return (
    <div className="ardy-tab-header">
      <div className="ardy-transport" role="group" aria-label={t("Playback")}>
        <button
          type="button"
          className="icon-btn ardy-tool-btn"
          title={t("Previous frame (J)")}
          disabled={busy}
          onClick={() =>
            ardyStore.setPlayhead(animation.playheadFrame - 1, false, animation.id)
          }
        >
          <ChevronLeft size={15} />
        </button>
        <button
          type="button"
          className="icon-btn ardy-tool-btn primary"
          title={animation.playing ? t("Pause (Space)") : t("Play (Space)")}
          disabled={busy || !animation.clip}
          onClick={() => ardyStore.togglePlaying(animation.id)}
        >
          {animation.playing ? <Pause size={15} /> : <Play size={15} />}
        </button>
        <button
          type="button"
          className="icon-btn ardy-tool-btn"
          title={t("Next frame (K)")}
          disabled={busy}
          onClick={() =>
            ardyStore.setPlayhead(animation.playheadFrame + 1, false, animation.id)
          }
        >
          <ChevronRight size={15} />
        </button>
        <span className="ardy-time-readout" title={t("Playhead")}>
          {Math.round(animation.playheadFrame)} / {end} ·{" "}
          {(animation.playheadFrame / fps).toFixed(2)}s
          <span className="ardy-fps-readout"> · {fps} fps</span>
        </span>
        <span className={`ardy-tab-status status-${animation.status}${animation.dirty ? " dirty" : ""}`}>
          {statusText}
        </span>
      </div>

      <div className="ardy-toolbar-actions">
        <button
          type="button"
          className={`btn subtle small ardy-tool-btn${animation.inPlace ? " active" : ""}`}
          title={t("In place: remove horizontal root motion; keep height and rotations")}
          disabled={busy}
          aria-pressed={Boolean(animation.inPlace)}
          onClick={() => ardyStore.setInPlace(animation.id, !animation.inPlace)}
        >
          <Pin size={14} /> {t("In place")}
        </button>
        <button
          type="button"
          className={`btn subtle small ardy-tool-btn${waypointMode ? " active" : ""}`}
          title={t("Waypoint mode: click the ground to add a 2D Root waypoint")}
          disabled={busy}
          aria-pressed={waypointMode}
          onClick={onToggleWaypoint}
        >
          <Waypoints size={14} /> {t("Waypoint")}
        </button>
        <button
          type="button"
          className="btn subtle small ardy-tool-btn"
          title={t("Add a prompt segment")}
          disabled={busy}
          onClick={() => {
            const duration = Math.max(
              0.5,
              Math.min(
                snapshot.maxPromptSeconds,
                Number(getValue("animation.ardy", "duration")) || 5
              )
            );
            ardyStore.addPrompt(animation.id, undefined, duration);
          }}
        >
          <Plus size={14} /> {t("Prompt")}
        </button>
        <span className="ardy-zoom-group">
          <button
            type="button"
            className="icon-btn ardy-tool-btn"
            title={t("Zoom out")}
            disabled={busy}
            onClick={() => ardyStore.setZoom(animation.zoom / 1.25, animation.id)}
          >
            <ZoomOut size={14} />
          </button>
          <button
            type="button"
            className="icon-btn ardy-tool-btn"
            title={t("Zoom in")}
            disabled={busy}
            onClick={() => ardyStore.setZoom(animation.zoom * 1.25, animation.id)}
          >
            <ZoomIn size={14} />
          </button>
        </span>
        <button
          type="button"
          className="btn primary small ardy-generate-btn"
          title={
            busy
              ? t("Generating animations…")
              : !hasText
                ? t("Write a prompt in the timeline first")
                : !needsGeneration
                  ? t("This animation is up to date")
                  : t("Generate this animation in the editor job queue")
          }
          disabled={generateDisabled}
          onClick={() => onGenerate(animation.id)}
        >
          {busy ? (
            <>
              <LoaderCircle size={14} className="spinner" />
              {animation.status === "queued" ? t("Queued…") : t("Generating…")}
            </>
          ) : (
            <>
              <Sparkles size={14} />
              {t("Generate animations")}
            </>
          )}
        </button>
      </div>
      {animation.prompts.length > 0 && (
        <span className="ardy-tab-meta">
          {animation.prompts.filter((prompt) => prompt.text.trim()).length} prompt(s) ·{" "}
          {(animationDurationFrames(animation) / fps).toFixed(1)}s
        </span>
      )}
    </div>
  );
}
