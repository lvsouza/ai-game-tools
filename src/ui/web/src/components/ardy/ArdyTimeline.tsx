import { useEffect, useRef, useState } from "react";
import { LoaderCircle, Trash2, WandSparkles } from "lucide-react";
import { useWorkspace } from "../../state/store";
import { usePromptAiActions } from "../../hooks/usePromptAiActions";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import {
  activeAnimation,
  animationIsBusy,
  animationTimelineEnd,
  selectedItems,
} from "../../ardy/timeline";
import {
  ARDY_TRACKS,
  clipDisplayFrames,
  trackMeta,
  type ArdyAnimation,
  type ArdyConstraint,
  type ArdyTrack,
} from "../../ardy/types";
import { NumField } from "./NumField";

const LABEL_WIDTH = 104;
const BASE_PX_PER_FRAME = 1.15;
const TICK_STEPS = [1, 2, 5, 10, 15, 30, 60, 90, 150, 300, 600, 900, 1800];

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

export function ArdyTimeline() {
  const snapshot = useArdyStore();
  const { t } = useWorkspace();
  const animation = activeAnimation(snapshot);
  if (!animation) {
    return (
      <div className="ardy-timeline empty">
        <div className="ardy-tl-empty">
          {t("Use + to create an animation tab.")}
        </div>
      </div>
    );
  }
  return <ArdyTimelineContent animation={animation} />;
}

function ArdyTimelineContent({ animation }: { animation: ArdyAnimation }) {
  const snapshot = useArdyStore();
  const { getValue, toast, t } = useWorkspace();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(0);
  const [editingPromptId, setEditingPromptId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState("");
  const busy = animationIsBusy(animation);
  const inlinePromptAi = usePromptAiActions({
    toolId: "animation.ardy",
    fieldName: "prompt",
    text: editingText,
    onChange: setEditingText,
    disabled: busy,
  });
  const fps = snapshot.fps;
  const zoom = animation.zoom || 1.15;
  const pxPerFrame = zoom * BASE_PX_PER_FRAME;
  const laneWidth = Math.max(160, width - LABEL_WIDTH);
  const totalFrames = animationTimelineEnd(snapshot, animation);
  const visibleFrames = laneWidth / pxPerFrame;
  const maxPan = Math.max(0, totalFrames - visibleFrames + fps);
  const viewStart = clamp(animation.pan || 0, 0, maxPan);
  const selected = selectedItems(snapshot);
  const selectedConstraint = selected.constraint;
  const clip = animation.clip;

  const viewRef = useRef({ viewStart, pxPerFrame, laneWidth, visibleFrames, busy });
  viewRef.current = { viewStart, pxPerFrame, laneWidth, visibleFrames, busy };

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const update = () => setWidth(element.clientWidth);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if ((animation.pan || 0) > maxPan) ardyStore.setPan(maxPan, animation.id);
  }, [animation.id, animation.pan, maxPan]);

  useEffect(() => {
    if (!animation.playing) return;
    const offset = animation.playheadFrame - viewStart;
    if (offset < 0 || offset > visibleFrames * 0.92) {
      ardyStore.setPan(
        Math.max(0, animation.playheadFrame - Math.round(visibleFrames * 0.1)),
        animation.id
      );
    }
  }, [animation.playing, animation.playheadFrame, animation.id, viewStart, visibleFrames]);

  const frameFromClientX = (clientX: number): number => {
    const rect = containerRef.current?.getBoundingClientRect();
    const left = rect ? rect.left : 0;
    const x = clientX - left - LABEL_WIDTH;
    const view = viewRef.current;
    return Math.max(0, Math.round(view.viewStart + x / view.pxPerFrame));
  };

  const autoPan = (clientX: number) => {
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) return;
    const view = viewRef.current;
    const x = clientX - rect.left;
    const edge = 28;
    const step = Math.max(1, Math.round(view.visibleFrames * 0.06));
    const state = ardyStore.getSnapshot();
    const target = activeAnimation(state);
    if (!target) return;
    if (x < LABEL_WIDTH + edge) {
      ardyStore.setPan(Math.max(0, target.pan - step), target.id);
    } else if (x > rect.width - edge) {
      ardyStore.setPan(target.pan + step, target.id);
    }
  };

  const startDrag = (
    event: React.PointerEvent,
    onMove: (frame: number, moveEvent: PointerEvent) => void,
    onEnd?: () => void
  ) => {
    if (viewRef.current.busy || event.button !== 0) return;
    const startX = event.clientX;
    const move = (moveEvent: PointerEvent) => {
      if (Math.abs(moveEvent.clientX - startX) > 1) autoPan(moveEvent.clientX);
      onMove(frameFromClientX(moveEvent.clientX), moveEvent);
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      onEnd?.();
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const zoomAt = (nextZoom: number, clientX?: number) => {
    const rect = containerRef.current?.getBoundingClientRect();
    const clamped = clamp(nextZoom, 0.15, 12);
    const nextPx = clamped * BASE_PX_PER_FRAME;
    const x = clientX !== undefined && rect ? clientX - rect.left - LABEL_WIDTH : laneWidth / 2;
    const frameAtPointer = viewStart + x / pxPerFrame;
    const nextPan = Math.max(0, frameAtPointer - x / nextPx);
    ardyStore.setZoom(clamped, animation.id);
    ardyStore.setPan(nextPan, animation.id);
  };

  const handleWheel = (event: React.WheelEvent<HTMLDivElement>) => {
    if (busy) return;
    event.preventDefault();
    if (event.shiftKey || event.ctrlKey || event.metaKey) {
      const factor = event.deltaY < 0 ? 1.18 : 1 / 1.18;
      zoomAt(zoom * factor, event.clientX);
      return;
    }
    const deltaFrames = (event.deltaY + event.deltaX) / pxPerFrame;
    ardyStore.setPan(clamp(animation.pan + deltaFrames, 0, maxPan), animation.id);
  };

  const tickStep = TICK_STEPS.find((step) => step * pxPerFrame >= 58) || TICK_STEPS[TICK_STEPS.length - 1];
  const ticks: number[] = [];
  for (
    let frame = Math.max(0, Math.floor(viewStart / tickStep) * tickStep);
    frame <= viewStart + visibleFrames + tickStep;
    frame += tickStep
  ) {
    if (frame <= totalFrames) ticks.push(frame);
  }

  const defaultDurationSec = Math.max(
    0.5,
    Math.min(
      snapshot.maxPromptSeconds,
      Number(getValue("animation.ardy", "duration")) || 5
    )
  );

  const beginPromptEdit = (promptId: string, text: string) => {
    if (busy) return;
    inlinePromptAi.cancel();
    setEditingPromptId(promptId);
    setEditingText(text);
  };

  const commitPromptEdit = () => {
    if (!editingPromptId) return;
    inlinePromptAi.cancel();
    ardyStore.updatePrompt(
      editingPromptId,
      { text: editingText },
      animation.id
    );
    setEditingPromptId(null);
  };

  const addConstraintAt = (track: ArdyTrack, frame: number, interval: boolean) => {
    if (busy) return;
    if (track === "root2d") {
      if (interval) {
        const length = Math.max(2, Math.round(fps));
        ardyStore.addConstraint(
          {
            track,
            kind: "interval",
            startFrame: frame,
            endFrame: frame + length,
            x: 0,
            z: 0,
            heading: 0,
            endX: 0,
            endZ: 0,
            endHeading: 0,
            dense: true,
          },
          animation.id
        );
      } else {
        ardyStore.addConstraint(
          { track, kind: "keyframe", startFrame: frame, x: 0, z: 0, heading: 0 },
          animation.id
        );
      }
      return;
    }
    if (!clip) {
      toast(t("Generate this animation first to capture a pose keyframe."), "error");
      return;
    }
    if (!clip.npzPath) {
      toast(t("This generated animation has no stored motion file."), "error");
      return;
    }
    const sourceFrame = clamp(
      clip.trimInFrame + frame,
      0,
      Math.max(0, clip.sourceDurationFrames - 1)
    );
    ardyStore.addConstraint(
      {
        track,
        kind: "keyframe",
        startFrame: frame,
        x: 0,
        z: 0,
        heading: 0,
        clipId: animation.id,
        clipFrame: sourceFrame,
      },
      animation.id
    );
  };

  const renderConstraint = (item: ArdyConstraint, color: string) => {
    const isSelected =
      snapshot.selection?.kind === "constraint" && snapshot.selection.id === item.id;
    if (item.kind === "interval") {
      const end = item.endFrame ?? item.startFrame + 1;
      const left = (item.startFrame - viewStart) * pxPerFrame;
      const width = Math.max(4, (end - item.startFrame) * pxPerFrame);
      const original = { start: item.startFrame, end };
      return (
        <div
          key={item.id}
          className={`ardy-tl-interval${isSelected ? " selected" : ""}`}
          style={{ left, width, backgroundColor: `${color}55`, borderColor: color }}
          title={`${trackMeta(item.track).label} · ${item.startFrame}-${end}`}
          onPointerDown={(event) => {
            if (event.button !== 0) return;
            event.stopPropagation();
            ardyStore.select({ kind: "constraint", id: item.id });
            const pressFrame = frameFromClientX(event.clientX);
            startDrag(event, (frame) => {
              const delta = frame - pressFrame;
              ardyStore.updateConstraint(
                item.id,
                { startFrame: original.start + delta, endFrame: original.end + delta },
                animation.id
              );
            });
          }}
          onContextMenu={(event) => {
            event.preventDefault();
            if (!busy) ardyStore.removeConstraint(item.id, animation.id);
          }}
        >
          <span
            className="ardy-tl-interval-handle left"
            onPointerDown={(event) => {
              event.stopPropagation();
              ardyStore.select({ kind: "constraint", id: item.id });
              const pressFrame = frameFromClientX(event.clientX);
              startDrag(event, (frame) => {
                const delta = frame - pressFrame;
                ardyStore.updateConstraint(
                  item.id,
                  {
                    startFrame: original.start + delta,
                    endFrame: Math.max(original.start + delta + 1, original.end),
                  },
                  animation.id
                );
              });
            }}
          />
          <span
            className="ardy-tl-interval-handle right"
            onPointerDown={(event) => {
              event.stopPropagation();
              ardyStore.select({ kind: "constraint", id: item.id });
              const pressFrame = frameFromClientX(event.clientX);
              startDrag(event, (frame) => {
                const delta = frame - pressFrame;
                ardyStore.updateConstraint(
                  item.id,
                  {
                    startFrame: original.start,
                    endFrame: Math.max(original.start + 1, original.end + delta),
                  },
                  animation.id
                );
              });
            }}
          />
        </div>
      );
    }
    return (
      <div
        key={item.id}
        className={`ardy-tl-marker${isSelected ? " selected" : ""}`}
        style={{ left: (item.startFrame - viewStart) * pxPerFrame, backgroundColor: color }}
        title={`${trackMeta(item.track).label} · frame ${item.startFrame}`}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          event.stopPropagation();
          ardyStore.select({ kind: "constraint", id: item.id });
          const pressFrame = frameFromClientX(event.clientX);
          startDrag(event, (frame) => {
            ardyStore.updateConstraint(
              item.id,
              { startFrame: item.startFrame + (frame - pressFrame) },
              animation.id
            );
          });
        }}
        onContextMenu={(event) => {
          event.preventDefault();
          if (!busy) ardyStore.removeConstraint(item.id, animation.id);
        }}
      />
    );
  };

  const playheadOffset = (animation.playheadFrame - viewStart) * pxPerFrame;
  const trimStart = clip ? clip.trimInFrame : 0;
  const trimEnd = clip ? clip.trimOutFrame : 0;

  return (
    <div
      className={`ardy-timeline${busy ? " is-busy" : ""}`}
      ref={containerRef}
      aria-busy={busy}
      aria-label={t("Animation timeline")}
      onContextMenu={(event) => event.preventDefault()}
    >
      <div className="ardy-tl-body">
        <div className="ardy-tl-row ardy-tl-headrow">
          <div className="ardy-tl-label ardy-tl-corner">{t("Timeline")}</div>
          <div
            className="ardy-tl-lane ardy-tl-ruler"
            onWheel={handleWheel}
            onPointerDown={(event) => {
              if (event.button !== 0 || busy) return;
              const frame = frameFromClientX(event.clientX);
              ardyStore.clearSelection();
              ardyStore.setPlayhead(frame, false, animation.id);
              startDrag(event, (next) => ardyStore.setPlayhead(next, false, animation.id));
            }}
            title={t("Click or drag to move the playhead")}
          >
            {ticks.map((frame) => (
              <span key={frame} className="ardy-tl-tick" style={{ left: (frame - viewStart) * pxPerFrame }}>
                {frame}
              </span>
            ))}
          </div>
        </div>

        <div className="ardy-tl-row">
          <div className="ardy-tl-label">
            <span>{t("Prompts")}</span>
          </div>
          <div
            className="ardy-tl-lane ardy-tl-prompts-lane"
            onWheel={handleWheel}
            onDoubleClick={(event) => {
              if (event.target !== event.currentTarget || busy) return;
              ardyStore.addPrompt(
                animation.id,
                frameFromClientX(event.clientX),
                defaultDurationSec
              );
            }}
          >
            {animation.prompts.length === 0 && (
              <span className="ardy-tl-empty-hint">
                {t("Double-click here or use Add prompt")}
              </span>
            )}
            {animation.prompts.map((prompt) => {
              const left = (prompt.startFrame - viewStart) * pxPerFrame;
              const blockWidth = Math.max(8, (prompt.endFrame - prompt.startFrame) * pxPerFrame);
              const isSelected =
                snapshot.selection?.kind === "prompt" && snapshot.selection.id === prompt.id;
              const isEditing = editingPromptId === prompt.id;
              return (
                <div
                  key={prompt.id}
                  className={`ardy-tl-prompt${isSelected ? " selected" : ""}${
                    isEditing ? " editing" : ""
                  }`}
                  style={{ left, width: blockWidth, backgroundColor: prompt.color }}
                  title={prompt.text || t("empty prompt")}
                  onPointerDown={(event) => {
                    if (event.button !== 0 || isEditing) return;
                    if ((event.target as HTMLElement).classList.contains("ardy-tl-handle")) return;
                    event.stopPropagation();
                    ardyStore.select({ kind: "prompt", id: prompt.id });
                    const pressFrame = frameFromClientX(event.clientX);
                    const originalStart = prompt.startFrame;
                    startDrag(event, (frame) => {
                      ardyStore.movePrompt(
                        prompt.id,
                        originalStart + (frame - pressFrame),
                        animation.id
                      );
                    });
                  }}
                  onDoubleClick={(event) => {
                    if (busy) return;
                    if ((event.target as HTMLElement).classList.contains("ardy-tl-handle")) return;
                    event.stopPropagation();
                    ardyStore.select({ kind: "prompt", id: prompt.id });
                    beginPromptEdit(prompt.id, prompt.text);
                  }}
                  onContextMenu={(event) => {
                    event.preventDefault();
                    if (!busy) ardyStore.removePrompt(prompt.id, animation.id);
                  }}
                >
                  <span
                    className="ardy-tl-handle left"
                    onPointerDown={(event) => {
                      event.stopPropagation();
                      ardyStore.select({ kind: "prompt", id: prompt.id });
                      const originalEnd = prompt.endFrame;
                      startDrag(event, (frame) => {
                        ardyStore.updatePrompt(
                          prompt.id,
                          { startFrame: frame, endFrame: originalEnd },
                          animation.id
                        );
                      });
                    }}
                  />
                  {isEditing ? (
                    <span
                      className="ardy-tl-prompt-editor"
                      onPointerDown={(event) => event.stopPropagation()}
                      onBlur={(event) => {
                        const next = event.relatedTarget as Node | null;
                        if (next && event.currentTarget.contains(next)) return;
                        commitPromptEdit();
                      }}
                    >
                      <textarea
                        className="ardy-tl-prompt-inline"
                        autoFocus
                        readOnly={inlinePromptAi.busy !== null || busy}
                        value={editingText}
                        placeholder={t("A person walks forward.")}
                        onChange={(event) => setEditingText(event.target.value)}
                        onPointerDown={(event) => event.stopPropagation()}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" && !event.shiftKey) {
                            event.preventDefault();
                            if (inlinePromptAi.busy === null) commitPromptEdit();
                          } else if (event.key === "Escape") {
                            event.preventDefault();
                            inlinePromptAi.cancel();
                            setEditingPromptId(null);
                            setEditingText("");
                          }
                        }}
                      />
                      <span className="ardy-tl-prompt-ai">
                        <button
                          type="button"
                          className="prompt-action-btn"
                          title={inlinePromptAi.translateTitle}
                          aria-label={inlinePromptAi.translateTitle}
                          disabled={inlinePromptAi.actionsBlocked}
                          onPointerDown={(event) => {
                            event.preventDefault();
                            event.stopPropagation();
                          }}
                          onClick={(event) => {
                            event.stopPropagation();
                            void inlinePromptAi.runAction("translate");
                          }}
                        >
                          {inlinePromptAi.busy === "translate" ? (
                            <LoaderCircle size={12} className="spinner" />
                          ) : (
                            <span className="prompt-action-glyph">T</span>
                          )}
                        </button>
                        <button
                          type="button"
                          className="prompt-action-btn"
                          title={inlinePromptAi.improveTitle}
                          aria-label={inlinePromptAi.improveTitle}
                          disabled={inlinePromptAi.actionsBlocked}
                          onPointerDown={(event) => {
                            event.preventDefault();
                            event.stopPropagation();
                          }}
                          onClick={(event) => {
                            event.stopPropagation();
                            void inlinePromptAi.runAction("improve");
                          }}
                        >
                          {inlinePromptAi.busy === "improve" ? (
                            <LoaderCircle size={12} className="spinner" />
                          ) : (
                            <WandSparkles size={12} />
                          )}
                        </button>
                      </span>
                    </span>
                  ) : (
                    <>
                      <span className="ardy-tl-prompt-text">
                        {prompt.text.trim() ? prompt.text : t("empty prompt")}
                      </span>
                      <span className="ardy-tl-prompt-dur">
                        {((prompt.endFrame - prompt.startFrame) / fps).toFixed(1)}s
                      </span>
                    </>
                  )}
                  <span
                    className="ardy-tl-handle right"
                    onPointerDown={(event) => {
                      event.stopPropagation();
                      ardyStore.select({ kind: "prompt", id: prompt.id });
                      const originalStart = prompt.startFrame;
                      startDrag(event, (frame) => {
                        ardyStore.updatePrompt(
                          prompt.id,
                          { startFrame: originalStart, endFrame: frame },
                          animation.id
                        );
                      });
                    }}
                  />
                </div>
              );
            })}
          </div>
        </div>

        <div className="ardy-tl-row">
          <div className="ardy-tl-label">
            <span>{t("Result")}</span>
          </div>
          <div className="ardy-tl-lane ardy-tl-result-lane" onWheel={handleWheel}>
            {!clip && (
              <span className="ardy-tl-empty-hint">
                {t("Generate this animation to see its clip here")}
              </span>
            )}
            {clip && (
              <>
                <div
                  className="ardy-tl-clip-base"
                  style={{
                    left: 0,
                    width: Math.max(8, clip.sourceDurationFrames * pxPerFrame),
                  }}
                  title={`${animation.name} · ${(clipDisplayFrames(clip) / clip.fps).toFixed(2)}s`}
                  onContextMenu={(event) => {
                    event.preventDefault();
                    if (!busy) ardyStore.removeClip(animation.id);
                  }}
                />
                <div
                  className="ardy-tl-clip selected"
                  style={{
                    left: (trimStart - viewStart) * pxPerFrame,
                    width: Math.max(8, (trimEnd - trimStart) * pxPerFrame),
                  }}
                  title={`${animation.name} · ${(clipDisplayFrames(clip) / clip.fps).toFixed(2)}s`}
                  onContextMenu={(event) => {
                    event.preventDefault();
                    if (!busy) ardyStore.removeClip(animation.id);
                  }}
                >
                  <span className="ardy-tl-handle left" />
                  <span className="ardy-tl-clip-name">{animation.name}</span>
                  <span className="ardy-tl-clip-action">{clip.actionName}</span>
                  <span className="ardy-tl-clip-dur">
                    {(clipDisplayFrames(clip) / clip.fps).toFixed(2)}s
                  </span>
                  <span className="ardy-tl-handle right" />
                </div>
                <span
                  className="ardy-tl-trim-handle"
                  style={{ left: (trimStart - viewStart) * pxPerFrame }}
                  title={t("Trim start")}
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    const press = frameFromClientX(event.clientX);
                    const originalIn = clip.trimInFrame;
                    const originalOut = clip.trimOutFrame;
                    startDrag(event, (frame) => {
                      const nextIn = clamp(originalIn + (frame - press), 0, originalOut - 1);
                      ardyStore.updateClip(
                        animation.id,
                        { trimInFrame: nextIn },
                        animation.id
                      );
                    });
                  }}
                />
                <span
                  className="ardy-tl-trim-handle"
                  style={{ left: (trimEnd - viewStart) * pxPerFrame }}
                  title={t("Trim end")}
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    const press = frameFromClientX(event.clientX);
                    const originalOut = clip.trimOutFrame;
                    startDrag(event, (frame) => {
                      const nextOut = clamp(
                        originalOut + (frame - press),
                        clip.trimInFrame + 1,
                        clip.sourceDurationFrames
                      );
                      ardyStore.updateClip(
                        animation.id,
                        { trimOutFrame: nextOut },
                        animation.id
                      );
                    });
                  }}
                />
              </>
            )}
          </div>
        </div>

        {ARDY_TRACKS.map((track) => {
          const items = animation.constraints.filter((item) => item.track === track.id);
          return (
            <div className="ardy-tl-row ardy-tl-constraint-row" key={track.id}>
              <div className="ardy-tl-label">
                <span className="ardy-tl-track-dot" style={{ backgroundColor: track.color }} />
                <span>{t(track.label)}</span>
              </div>
              <div
                className="ardy-tl-lane ardy-tl-constraint-lane"
                onWheel={handleWheel}
                onPointerDown={(event) => {
                  if (event.target !== event.currentTarget || event.button !== 0) return;
                  event.stopPropagation();
                  const frame = frameFromClientX(event.clientX);
                  addConstraintAt(track.id, frame, event.ctrlKey || event.metaKey);
                }}
                title={
                  track.id === "root2d"
                    ? t("Click to add a waypoint · Ctrl/Cmd+click for a trajectory interval · right-click to delete")
                    : t("Click to add a pose target from the generated animation · right-click to delete")
                }
              >
                {items.map((item) => renderConstraint(item, track.color))}
                {items.length === 0 && (
                  <span className="ardy-tl-empty-hint small">
                    {track.id === "root2d" ? t("click waypoint") : t("click pose")}
                  </span>
                )}
              </div>
            </div>
          );
        })}

        <div
          className="ardy-tl-playhead"
          style={{ left: LABEL_WIDTH + playheadOffset }}
          aria-hidden="true"
        >
          <span className="ardy-tl-playhead-tag">{Math.round(animation.playheadFrame)}</span>
        </div>
      </div>

      {selectedConstraint && (
        <div className="ardy-constraint-popover" role="dialog" aria-label={t("Constraint")}>
          <span className="ardy-prop-title">
            <span
              className="ardy-prop-dot"
              style={{ backgroundColor: trackMeta(selectedConstraint.track).color }}
            />
            {t(trackMeta(selectedConstraint.track).label)}
          </span>
          <NumField
            label={t("Frame")}
            value={selectedConstraint.startFrame}
            step={1}
            min={0}
            disabled={busy}
            onChange={(value) =>
              ardyStore.updateConstraint(
                selectedConstraint.id,
                { startFrame: value },
                animation.id
              )
            }
          />
          {selectedConstraint.kind === "interval" && (
            <NumField
              label={t("End frame")}
              value={selectedConstraint.endFrame ?? selectedConstraint.startFrame + 1}
              step={1}
              min={selectedConstraint.startFrame + 1}
              disabled={busy}
              onChange={(value) =>
                ardyStore.updateConstraint(
                  selectedConstraint.id,
                  { endFrame: value },
                  animation.id
                )
              }
            />
          )}
          {selectedConstraint.track === "root2d" ? (
            <>
              <NumField
                label="X"
                value={selectedConstraint.x}
                step={0.1}
                disabled={busy}
                onChange={(value) =>
                  ardyStore.updateConstraint(selectedConstraint.id, { x: value }, animation.id)
                }
              />
              <NumField
                label="Z"
                value={selectedConstraint.z}
                step={0.1}
                disabled={busy}
                onChange={(value) =>
                  ardyStore.updateConstraint(selectedConstraint.id, { z: value }, animation.id)
                }
              />
              <NumField
                label={t("Heading")}
                value={selectedConstraint.heading}
                step={5}
                disabled={busy}
                onChange={(value) =>
                  ardyStore.updateConstraint(
                    selectedConstraint.id,
                    { heading: value },
                    animation.id
                  )
                }
              />
              {selectedConstraint.kind === "interval" && (
                <>
                  <NumField
                    label={t("End X")}
                    value={selectedConstraint.endX ?? selectedConstraint.x}
                    step={0.1}
                    disabled={busy}
                    onChange={(value) =>
                      ardyStore.updateConstraint(
                        selectedConstraint.id,
                        { endX: value },
                        animation.id
                      )
                    }
                  />
                  <NumField
                    label={t("End Z")}
                    value={selectedConstraint.endZ ?? selectedConstraint.z}
                    step={0.1}
                    disabled={busy}
                    onChange={(value) =>
                      ardyStore.updateConstraint(
                        selectedConstraint.id,
                        { endZ: value },
                        animation.id
                      )
                    }
                  />
                  <label className="ardy-prop-check">
                    <input
                      type="checkbox"
                      checked={selectedConstraint.dense !== false}
                      disabled={busy}
                      onChange={(event) =>
                        ardyStore.updateConstraint(
                          selectedConstraint.id,
                          { dense: event.target.checked },
                          animation.id
                        )
                      }
                    />
                    {t("Dense")}
                  </label>
                </>
              )}
            </>
          ) : (
            <>
              {selectedConstraint.position && (
                <>
                  <NumField
                    label="X"
                    value={selectedConstraint.position[0]}
                    step={0.1}
                    disabled={busy}
                    onChange={(value) =>
                      ardyStore.updateConstraint(
                        selectedConstraint.id,
                        {
                          position: [
                            value,
                            selectedConstraint.position?.[1] ?? 0,
                            selectedConstraint.position?.[2] ?? 0,
                          ],
                        },
                        animation.id
                      )
                    }
                  />
                  <NumField
                    label="Y"
                    value={selectedConstraint.position[1]}
                    step={0.1}
                    disabled={busy}
                    onChange={(value) =>
                      ardyStore.updateConstraint(
                        selectedConstraint.id,
                        {
                          position: [
                            selectedConstraint.position?.[0] ?? 0,
                            value,
                            selectedConstraint.position?.[2] ?? 0,
                          ],
                        },
                        animation.id
                      )
                    }
                  />
                  <NumField
                    label="Z"
                    value={selectedConstraint.position[2]}
                    step={0.1}
                    disabled={busy}
                    onChange={(value) =>
                      ardyStore.updateConstraint(
                        selectedConstraint.id,
                        {
                          position: [
                            selectedConstraint.position?.[0] ?? 0,
                            selectedConstraint.position?.[1] ?? 0,
                            value,
                          ],
                        },
                        animation.id
                      )
                    }
                  />
                </>
              )}
              <span className="ardy-prop-status">
                {selectedConstraint.position
                  ? t("Edited in 3D")
                  : selectedConstraint.clipFrame !== undefined
                    ? `${t("captured from clip")} · #${selectedConstraint.clipFrame}`
                    : t("No source clip")}
              </span>
            </>
          )}
          <button
            type="button"
            className="btn subtle small danger"
            disabled={busy}
            title={t("Remove constraint")}
            onClick={() => ardyStore.removeConstraint(selectedConstraint.id, animation.id)}
          >
            <Trash2 size={13} />
          </button>
          <button
            type="button"
            className="btn subtle small"
            onClick={() => ardyStore.clearSelection()}
          >
            {t("Close")}
          </button>
        </div>
      )}
    </div>
  );
}
