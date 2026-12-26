import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  type WheelEvent as ReactWheelEvent,
} from "react";
import {
  LoaderCircle,
  Pause,
  Play,
  Scissors,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { formatDuration } from "../../api/client";
import { audioEditorStore } from "../../audio/audioEditorStore";
import {
  effectiveTrimEnd,
  keepIntervals,
  type TimeRange,
} from "../../audio/audioPreview";
import type { AudioEditState } from "../../audio/types";
import { useWorkspace } from "../../state/store";

const LABEL_WIDTH = 104;
const BASE_PX_PER_SECOND = 64;
const MIN_ZOOM = 0.05;
const MAX_ZOOM = 12;
const MAX_FIT_ZOOM = 8;
const TICK_STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300];

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function preciseTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0s";
  if (seconds >= 60) {
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    return `${minutes}:${rest.toFixed(2).padStart(5, "0")}`;
  }
  return `${seconds.toFixed(2)}s`;
}

interface AudioTimelineProps {
  peaks: number[];
  duration: number;
  edits: AudioEditState;
  selection: TimeRange | null;
  playheadOriginal: number;
  playheadEdited: number;
  totalEdited: number;
  playing: boolean;
  previewLoading: boolean;
  canPlay: boolean;
  onTogglePlay: () => void;
  onSelectionChange: (range: TimeRange | null) => void;
  onTrimChange: (patch: { trimStart?: number; trimEnd?: number }) => void;
  onSeekOriginal: (time: number) => void;
  onCutSelection: () => void;
}

export function AudioTimeline({
  peaks,
  duration,
  edits,
  selection,
  playheadOriginal,
  playheadEdited,
  totalEdited,
  playing,
  previewLoading,
  canPlay,
  onTogglePlay,
  onSelectionChange,
  onTrimChange,
  onSeekOriginal,
  onCutSelection,
}: AudioTimelineProps) {
  const { t } = useWorkspace();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const waveLaneRef = useRef<HTMLDivElement | null>(null);
  const cutsLaneRef = useRef<HTMLDivElement | null>(null);
  const selectionActionRef = useRef<HTMLDivElement | null>(null);
  const cutFloatRef = useRef<HTMLDivElement | null>(null);
  const [selectionPos, setSelectionPos] = useState<{ left: number; top: number } | null>(null);
  const [cutPos, setCutPos] = useState<{ left: number; top: number; caret: number } | null>(null);
  const [width, setWidth] = useState(0);
  const [waveHeight, setWaveHeight] = useState(140);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState(0);
  const [fitted, setFitted] = useState(false);
  const [selectedCutId, setSelectedCutId] = useState<string | null>(null);

  const laneWidth = Math.max(160, width - LABEL_WIDTH);
  const pxPerSecond = zoom * BASE_PX_PER_SECOND;
  const visibleSeconds = laneWidth / pxPerSecond;
  const maxPan = Math.max(0, duration - visibleSeconds);
  const viewStart = clamp(pan, 0, maxPan);
  const intervals = useMemo(() => keepIntervals(edits, duration), [edits, duration]);
  const trimStart = clamp(edits.trimStart, 0, duration);
  const trimEnd = effectiveTrimEnd(edits, duration);
  const selectedCut = selectedCutId
    ? edits.cuts.find((cut) => cut.id === selectedCutId) || null
    : null;

  const viewRef = useRef({ viewStart, pxPerSecond, laneWidth, visibleSeconds, maxPan });
  viewRef.current = { viewStart, pxPerSecond, laneWidth, visibleSeconds, maxPan };

  const floatingRef = useRef({
    selection,
    selectedCut,
    viewStart,
    pxPerSecond,
    visibleSeconds,
  });
  floatingRef.current = {
    selection,
    selectedCut,
    viewStart,
    pxPerSecond,
    visibleSeconds,
  };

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
    const element = waveLaneRef.current;
    if (!element) return;
    const update = () => setWaveHeight(element.clientHeight);
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    setFitted(false);
    setPan(0);
    setSelectedCutId(null);
  }, [duration, peaks]);

  useEffect(() => {
    if (fitted || width <= 0 || duration <= 0) return;
    const fitZoom = clamp(
      laneWidth / Math.max(0.01, duration * BASE_PX_PER_SECOND),
      MIN_ZOOM,
      MAX_FIT_ZOOM
    );
    setZoom(fitZoom);
    setPan(0);
    setFitted(true);
  }, [fitted, width, duration, laneWidth]);

  useEffect(() => {
    if (pan > maxPan) setPan(maxPan);
  }, [pan, maxPan]);

  useEffect(() => {
    if (selectedCutId && !edits.cuts.some((cut) => cut.id === selectedCutId)) {
      setSelectedCutId(null);
    }
  }, [edits.cuts, selectedCutId]);

  useEffect(() => {
    if (!playing) return;
    const offset = playheadOriginal - viewStart;
    if (offset < 0 || offset > visibleSeconds * 0.92) {
      const next = clamp(playheadOriginal - visibleSeconds * 0.1, 0, maxPan);
      setPan(next);
    }
  }, [playing, playheadOriginal, viewStart, visibleSeconds, maxPan]);

  const measureFloating = useCallback(() => {
    const state = floatingRef.current;
    const selectionRange = state.selection;
    if (
      selectionRange &&
      selectionRange.end - selectionRange.start >= 0.01 &&
      waveLaneRef.current &&
      selectionActionRef.current
    ) {
      const laneRect = waveLaneRef.current.getBoundingClientRect();
      const centerX =
        laneRect.left +
        ((selectionRange.start + selectionRange.end) / 2 - state.viewStart) *
          state.pxPerSecond;
      const buttonRect = selectionActionRef.current.getBoundingClientRect();
      const buttonWidth = buttonRect.width || 96;
      const buttonHeight = buttonRect.height || 32;
      const left = clamp(
        centerX - buttonWidth / 2,
        8,
        Math.max(8, window.innerWidth - buttonWidth - 8)
      );
      const top = clamp(
        laneRect.bottom + 8,
        8,
        Math.max(8, window.innerHeight - buttonHeight - 8)
      );
      setSelectionPos({ left, top });
    } else {
      setSelectionPos(null);
    }

    const cut = state.selectedCut;
    if (cut && cutsLaneRef.current && cutFloatRef.current) {
      const visible =
        cut.end >= state.viewStart &&
        cut.start <= state.viewStart + state.visibleSeconds;
      if (!visible) {
        setCutPos(null);
      } else {
        const laneRect = cutsLaneRef.current.getBoundingClientRect();
        const centerX =
          laneRect.left +
          ((cut.start + cut.end) / 2 - state.viewStart) * state.pxPerSecond;
        const barRect = cutFloatRef.current.getBoundingClientRect();
        const barWidth = barRect.width || 220;
        const barHeight = barRect.height || 34;
        const left = clamp(
          centerX - barWidth / 2,
          8,
          Math.max(8, window.innerWidth - barWidth - 8)
        );
        const top = clamp(
          laneRect.bottom + 8,
          8,
          Math.max(8, window.innerHeight - barHeight - 8)
        );
        const caret = clamp(centerX - left, 14, Math.max(14, barWidth - 14));
        setCutPos({ left, top, caret });
      }
    } else {
      setCutPos(null);
    }
  }, []);

  useLayoutEffect(() => {
    measureFloating();
  }, [
    measureFloating,
    selection,
    selectedCut,
    viewStart,
    pxPerSecond,
    visibleSeconds,
    duration,
    width,
    waveHeight,
  ]);

  useEffect(() => {
    const update = () => measureFloating();
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [measureFloating]);

  useEffect(() => {
    if (!selection || selection.end - selection.start < 0.01) return;
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (!target) return;
      if (selectionActionRef.current?.contains(target)) return;
      if (waveLaneRef.current?.contains(target)) return;
      onSelectionChange(null);
    };
    window.addEventListener("pointerdown", handlePointerDown);
    return () => window.removeEventListener("pointerdown", handlePointerDown);
  }, [selection, onSelectionChange]);

  const timeFromClientX = (clientX: number): number => {
    const rect = containerRef.current?.getBoundingClientRect();
    const left = rect ? rect.left : 0;
    const x = clientX - left - LABEL_WIDTH;
    const view = viewRef.current;
    return clamp(view.viewStart + x / view.pxPerSecond, 0, duration);
  };

  const xForTime = (time: number): number => (time - viewStart) * pxPerSecond;

  const autoPan = (clientX: number) => {
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) return;
    const view = viewRef.current;
    const x = clientX - rect.left;
    const edge = 28;
    const step = Math.max(0.05, view.visibleSeconds * 0.06);
    if (x < LABEL_WIDTH + edge) {
      setPan((current) => clamp(current - step, 0, view.maxPan));
    } else if (x > rect.width - edge) {
      setPan((current) => clamp(current + step, 0, view.maxPan));
    }
  };

  const startDrag = (
    event: ReactPointerEvent,
    onMove: (time: number) => void,
    onEnd?: () => void
  ) => {
    if (event.button !== 0) return;
    const startX = event.clientX;
    const move = (moveEvent: PointerEvent) => {
      if (Math.abs(moveEvent.clientX - startX) > 1) autoPan(moveEvent.clientX);
      onMove(timeFromClientX(moveEvent.clientX));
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
    const clamped = clamp(nextZoom, MIN_ZOOM, MAX_ZOOM);
    const nextPx = clamped * BASE_PX_PER_SECOND;
    const x = clientX !== undefined && rect ? clientX - rect.left - LABEL_WIDTH : laneWidth / 2;
    const timeAtPointer = viewStart + x / pxPerSecond;
    const nextVisible = laneWidth / nextPx;
    const nextMaxPan = Math.max(0, duration - nextVisible);
    setZoom(clamped);
    setPan(clamp(timeAtPointer - x / nextPx, 0, nextMaxPan));
    setFitted(true);
  };

  const fitView = () => {
    const fitZoom = clamp(
      laneWidth / Math.max(0.01, duration * BASE_PX_PER_SECOND),
      MIN_ZOOM,
      MAX_FIT_ZOOM
    );
    setZoom(fitZoom);
    setPan(0);
    setFitted(true);
  };

  const handleWheel = (event: ReactWheelEvent<HTMLDivElement>) => {
    if (event.shiftKey || event.ctrlKey || event.metaKey) {
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.18 : 1 / 1.18;
      zoomAt(zoom * factor, event.clientX);
      return;
    }
    event.preventDefault();
    const deltaSeconds = (event.deltaY + event.deltaX) / pxPerSecond;
    setPan(clamp(pan + deltaSeconds, 0, maxPan));
  };

  const tickStep =
    TICK_STEPS.find((step) => step * pxPerSecond >= 64) ||
    TICK_STEPS[TICK_STEPS.length - 1];
  const ticks: number[] = [];
  const firstTick = Math.max(0, Math.floor(viewStart / tickStep));
  const lastTick = Math.ceil((viewStart + visibleSeconds) / tickStep);
  for (let index = firstTick; index <= lastTick; index += 1) {
    const time = index * tickStep;
    if (time <= duration + 0.001) ticks.push(time);
  }

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || duration <= 0) return;
    const ratio = window.devicePixelRatio || 1;
    const canvasWidth = canvas.clientWidth;
    const canvasHeight = canvas.clientHeight;
    if (!canvasWidth || !canvasHeight) return;
    const targetWidth = Math.max(1, Math.round(canvasWidth * ratio));
    const targetHeight = Math.max(1, Math.round(canvasHeight * ratio));
    if (canvas.width !== targetWidth || canvas.height !== targetHeight) {
      canvas.width = targetWidth;
      canvas.height = targetHeight;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, canvasWidth, canvasHeight);

    const styles = getComputedStyle(document.documentElement);
    const accent = styles.getPropertyValue("--accent-2").trim() || "#a78bfa";
    const muted = "rgba(255,255,255,0.18)";
    const dim = "rgba(5, 8, 14, 0.52)";
    const cutColor = "rgba(248, 113, 113, 0.3)";
    const selectionColor = "rgba(96, 165, 250, 0.3)";
    const waveTop = 4;
    const waveArea = Math.max(10, canvasHeight - 8);
    const mid = canvasHeight / 2;

    const barStep = 3;
    const barWidth = 2;
    for (let x = 0; x < canvasWidth; x += barStep) {
      const time = viewStart + x / pxPerSecond;
      if (time < 0 || time > duration) continue;
      const peakIndex = clamp(
        Math.floor((time / duration) * peaks.length),
        0,
        Math.max(0, peaks.length - 1)
      );
      const value = peaks[peakIndex] ?? 0.4;
      const barHeight = Math.max(2, value * waveArea);
      const kept = intervals.some((range) => time >= range.start && time <= range.end);
      ctx.fillStyle = kept ? accent : muted;
      ctx.fillRect(x, mid - barHeight / 2, barWidth, barHeight);
    }

    if (trimStart > 0) {
      ctx.fillStyle = dim;
      ctx.fillRect(0, waveTop, clamp(xForTime(trimStart), 0, canvasWidth), waveArea);
    }
    if (trimEnd < duration) {
      const startX = clamp(xForTime(trimEnd), 0, canvasWidth);
      ctx.fillStyle = dim;
      ctx.fillRect(startX, waveTop, canvasWidth - startX, waveArea);
    }

    ctx.fillStyle = cutColor;
    for (const cut of edits.cuts) {
      const left = clamp(xForTime(cut.start), 0, canvasWidth);
      const right = clamp(xForTime(cut.end), 0, canvasWidth);
      if (right > left) ctx.fillRect(left, 0, right - left, canvasHeight);
    }

    if (selection && selection.end > selection.start) {
      const left = clamp(xForTime(selection.start), 0, canvasWidth);
      const right = clamp(xForTime(selection.end), 0, canvasWidth);
      if (right > left) {
        ctx.fillStyle = selectionColor;
        ctx.fillRect(left, 0, right - left, canvasHeight);
        ctx.strokeStyle = "rgba(96, 165, 250, 0.9)";
        ctx.lineWidth = 1;
        ctx.strokeRect(left + 0.5, 0.5, Math.max(0, right - left - 1), canvasHeight - 1);
      }
    }
  }, [
    duration,
    edits.cuts,
    intervals,
    peaks,
    pxPerSecond,
    selection,
    trimEnd,
    trimStart,
    viewStart,
    waveHeight,
  ]);

  useEffect(() => {
    draw();
  }, [draw]);

  const handleRulerPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    const time = timeFromClientX(event.clientX);
    onSelectionChange(null);
    setSelectedCutId(null);
    onSeekOriginal(time);
    startDrag(event, (next) => onSeekOriginal(next));
  };

  const handleWavePointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    setSelectedCutId(null);
    const anchor = timeFromClientX(event.clientX);
    let last = anchor;
    onSelectionChange({ start: anchor, end: anchor });
    startDrag(
      event,
      (time) => {
        last = time;
        onSelectionChange({ start: Math.min(anchor, time), end: Math.max(anchor, time) });
      },
      () => {
        if (Math.abs(last - anchor) < 0.02) {
          onSelectionChange(null);
          onSeekOriginal(anchor);
        }
      }
    );
  };

  const handleTrimStart = (event: ReactPointerEvent<HTMLSpanElement>) => {
    event.stopPropagation();
    onSelectionChange(null);
    setSelectedCutId(null);
    startDrag(event, (time) => {
      onTrimChange({ trimStart: clamp(time, 0, Math.max(0, trimEnd - 0.01)) });
    });
  };

  const handleTrimEnd = (event: ReactPointerEvent<HTMLSpanElement>) => {
    event.stopPropagation();
    onSelectionChange(null);
    setSelectedCutId(null);
    startDrag(event, (time) => {
      const next = clamp(time, Math.min(duration, trimStart + 0.01), duration);
      onTrimChange({ trimEnd: next >= duration - 0.001 ? 0 : next });
    });
  };

  const handleCutsLaneDoubleClick = (event: ReactMouseEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget) return;
    const time = timeFromClientX(event.clientX);
    const length = Math.min(duration, Math.max(0.2, duration * 0.05));
    const start = clamp(time - length / 2, 0, Math.max(0, duration - length));
    const end = Math.min(duration, start + length);
    const id = audioEditorStore.addCut(start, end);
    if (id) setSelectedCutId(id);
  };

  const playheadVisible =
    playheadOriginal >= viewStart - 0.0001 &&
    playheadOriginal <= viewStart + visibleSeconds + 0.0001;

  return (
    <>
      <div className="audio-tl-toolbar">
        <div className="audio-transport" role="group" aria-label={t("Playback")}>
          <button
            type="button"
            className="icon-btn audio-tool-btn primary"
            onClick={onTogglePlay}
            disabled={!canPlay || previewLoading}
            title={playing ? t("Pause") : t("Play edited preview")}
          >
            {playing ? <Pause size={15} /> : <Play size={15} style={{ marginLeft: 2 }} />}
          </button>
          <span className="audio-time-readout">
            {formatDuration(playheadEdited)} / {formatDuration(totalEdited)}
          </span>
          {previewLoading && (
            <span className="audio-preview-busy">
              <LoaderCircle size={13} className="spinner" /> {t("Updating preview…")}
            </span>
          )}
          {selection && selection.end - selection.start > 0.005 && (
            <span className="audio-selection-readout">
              {t("Selection")}: {preciseTime(selection.start)} – {preciseTime(selection.end)}
            </span>
          )}
        </div>
        <div className="audio-tl-actions">
          <span className="audio-zoom-group">
            <button
              type="button"
              className="icon-btn audio-tool-btn"
              title={t("Zoom out")}
              onClick={() => zoomAt(zoom / 1.25)}
            >
              <ZoomOut size={14} />
            </button>
            <button
              type="button"
              className="icon-btn audio-tool-btn"
              title={t("Zoom in")}
              onClick={() => zoomAt(zoom * 1.25)}
            >
              <ZoomIn size={14} />
            </button>
            <button
              type="button"
              className="btn subtle small"
              onClick={fitView}
              title={t("Fit to timeline")}
            >
              {t("Fit")}
            </button>
          </span>
        </div>
      </div>

      <div
        className="audio-timeline"
        ref={containerRef}
        onWheel={handleWheel}
        onContextMenu={(event) => event.preventDefault()}
        aria-label={t("Audio timeline")}
      >
        <div className="audio-tl-body">
          <div className="audio-tl-row audio-tl-headrow">
            <div className="audio-tl-label audio-tl-corner">{t("Timeline")}</div>
            <div
              className="audio-tl-lane audio-tl-ruler"
              onPointerDown={handleRulerPointerDown}
              title={t("Click or drag to move the playhead")}
            >
              {ticks.map((time) => (
                <span
                  key={time}
                  className="audio-tl-tick"
                  style={{ left: xForTime(time) }}
                >
                  {tickStep < 1 ? `${time.toFixed(1)}s` : formatDuration(time)}
                </span>
              ))}
            </div>
          </div>

          <div className="audio-tl-row audio-tl-wave-row">
            <div className="audio-tl-label">
              <span>{t("Waveform")}</span>
            </div>
            <div
              className="audio-tl-lane audio-tl-wave-lane"
              ref={waveLaneRef}
              onPointerDown={handleWavePointerDown}
              title={t(
                "Drag to select a range to cut · drag the trim handles to trim the start and end"
              )}
            >
              <canvas ref={canvasRef} aria-hidden="true" />
              <span
                className="audio-tl-trim-handle"
                style={{ left: clamp(xForTime(trimStart), 0, laneWidth) }}
                title={t("Trim start")}
                onPointerDown={handleTrimStart}
              />
              <span
                className="audio-tl-trim-handle"
                style={{ left: clamp(xForTime(trimEnd), 0, laneWidth) }}
                title={t("Trim end")}
                onPointerDown={handleTrimEnd}
              />
            </div>
          </div>

          <div className="audio-tl-row audio-tl-cuts-row">
            <div className="audio-tl-label">
              <span>{t("Cuts")}</span>
              {edits.cuts.length > 0 && (
                <span className="audio-tl-count">{edits.cuts.length}</span>
              )}
            </div>
            <div
              className="audio-tl-lane audio-tl-cuts-lane"
              ref={cutsLaneRef}
              onDoubleClick={handleCutsLaneDoubleClick}
              onPointerDown={(event) => {
                onSelectionChange(null);
                if (event.target === event.currentTarget) setSelectedCutId(null);
              }}
            >
              {edits.cuts.length === 0 && (
                <span className="audio-tl-empty-hint">
                  {t(
                    "Double-click to create a cut · drag handles to resize · right-click to delete"
                  )}
                </span>
              )}
              {edits.cuts.map((cut) => {
                const left = xForTime(cut.start);
                const blockWidth = Math.max(8, (cut.end - cut.start) * pxPerSecond);
                const selected = selectedCutId === cut.id;
                return (
                  <div
                    key={cut.id}
                    className={`audio-tl-cut${selected ? " selected" : ""}`}
                    style={{ left, width: blockWidth }}
                    title={`${preciseTime(cut.start)} – ${preciseTime(cut.end)}`}
                    onPointerDown={(event) => {
                      if (event.button !== 0) return;
                      event.stopPropagation();
                      onSelectionChange(null);
                      setSelectedCutId(cut.id);
                      const press = timeFromClientX(event.clientX);
                      const originalStart = cut.start;
                      const originalEnd = cut.end;
                      const length = originalEnd - originalStart;
                      startDrag(event, (time) => {
                        const delta = time - press;
                        const nextStart = clamp(originalStart + delta, 0, Math.max(0, duration - length));
                        audioEditorStore.updateCut(cut.id, {
                          start: nextStart,
                          end: nextStart + length,
                        });
                      });
                    }}
                    onContextMenu={(event) => {
                      event.preventDefault();
                      audioEditorStore.removeCut(cut.id);
                    }}
                  >
                    <span
                      className="audio-tl-cut-handle left"
                      onPointerDown={(event) => {
                        event.stopPropagation();
                        onSelectionChange(null);
                        setSelectedCutId(cut.id);
                        const originalEnd = cut.end;
                        startDrag(event, (time) => {
                          const nextStart = clamp(time, 0, Math.max(0, originalEnd - 0.02));
                          audioEditorStore.updateCut(cut.id, { start: nextStart });
                        });
                      }}
                    />
                    {blockWidth > 42 && (
                      <span className="audio-tl-cut-dur">
                        {(cut.end - cut.start).toFixed(2)}s
                      </span>
                    )}
                    <span
                      className="audio-tl-cut-handle right"
                      onPointerDown={(event) => {
                        event.stopPropagation();
                        onSelectionChange(null);
                        setSelectedCutId(cut.id);
                        const originalStart = cut.start;
                        startDrag(event, (time) => {
                          const nextEnd = clamp(time, originalStart + 0.02, duration);
                          audioEditorStore.updateCut(cut.id, { end: nextEnd });
                        });
                      }}
                    />
                  </div>
                );
              })}
            </div>
          </div>

          {playheadVisible && (
            <div
              className="audio-tl-playhead"
              style={{ left: LABEL_WIDTH + xForTime(playheadOriginal) }}
              aria-hidden="true"
            >
              <span className="audio-tl-playhead-tag">
                {preciseTime(playheadOriginal)}
              </span>
            </div>
          )}
        </div>

      </div>

      {selection && selection.end - selection.start >= 0.01 && (
        <div
          ref={selectionActionRef}
          className="audio-selection-action"
          style={{
            left: selectionPos ? `${selectionPos.left}px` : "-9999px",
            top: selectionPos ? `${selectionPos.top}px` : "-9999px",
            opacity: selectionPos ? 1 : 0,
            pointerEvents: selectionPos ? "auto" : "none",
          }}
          onPointerDown={(event) => event.stopPropagation()}
        >
          <button
            type="button"
            className="btn primary small audio-float-btn"
            onClick={onCutSelection}
            title={t("Cut selection")}
          >
            <Scissors size={14} /> {t("Cut")}
          </button>
        </div>
      )}

      {selectedCut && (
        <div
          ref={cutFloatRef}
          className="audio-cut-float"
          role="dialog"
          aria-label={t("Selected cut")}
          style={{
            left: cutPos ? `${cutPos.left}px` : "-9999px",
            top: cutPos ? `${cutPos.top}px` : "-9999px",
            opacity: cutPos ? 1 : 0,
            pointerEvents: cutPos ? "auto" : "none",
          }}
          onPointerDown={(event) => event.stopPropagation()}
        >
          <span
            className="audio-cut-float-caret"
            style={{ left: cutPos ? `${cutPos.caret}px` : "50%" }}
            aria-hidden="true"
          />
          <label className="audio-cut-float-field">
            <input
              type="number"
              aria-label={t("Start (s)")}
              title={t("Start (s)")}
              min={0}
              max={Math.max(0, selectedCut.end - 0.02)}
              step={0.01}
              value={Number(selectedCut.start.toFixed(3))}
              onChange={(event) => {
                const value = Number(event.target.value);
                if (!Number.isFinite(value)) return;
                audioEditorStore.updateCut(selectedCut.id, {
                  start: clamp(value, 0, Math.max(0, selectedCut.end - 0.02)),
                });
              }}
            />
            <span className="audio-cut-float-unit">s</span>
          </label>
          <span className="audio-cut-float-sep" aria-hidden="true">→</span>
          <label className="audio-cut-float-field">
            <input
              type="number"
              aria-label={t("End (s)")}
              title={t("End (s)")}
              min={Math.min(duration, selectedCut.start + 0.02)}
              max={duration}
              step={0.01}
              value={Number(selectedCut.end.toFixed(3))}
              onChange={(event) => {
                const value = Number(event.target.value);
                if (!Number.isFinite(value)) return;
                audioEditorStore.updateCut(selectedCut.id, {
                  end: clamp(
                    value,
                    Math.min(duration, selectedCut.start + 0.02),
                    duration
                  ),
                });
              }}
            />
            <span className="audio-cut-float-unit">s</span>
          </label>
          <span className="audio-cut-float-dur">
            {preciseTime(selectedCut.end - selectedCut.start)}
          </span>
          <button
            type="button"
            className="icon-btn audio-cut-float-remove"
            title={t("Remove cut")}
            aria-label={t("Remove cut")}
            onClick={() => audioEditorStore.removeCut(selectedCut.id)}
          >
            <Trash2 size={14} />
          </button>
        </div>
      )}
    </>
  );
}
