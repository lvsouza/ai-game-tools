import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { createPortal } from "react-dom";
import { Brush, Check, Eraser, RotateCcw, Trash2, X } from "lucide-react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import type { ToolField } from "../types";

interface MaskEditorModalProps {
  toolId: string;
  field: ToolField;
  sourceField: string;
  onClose: () => void;
}

interface Point {
  x: number;
  y: number;
}

interface Stroke {
  erase: boolean;
  size: number;
  points: Point[];
}

interface MaskState {
  strokes: Stroke[];
  baseCleared: boolean;
}

interface ImageDimensions {
  w: number;
  h: number;
}

const BRUSH_COLOR = "#ffffff";

function configureBrush(
  ctx: CanvasRenderingContext2D,
  size: number,
  erase: boolean
): void {
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = erase ? "destination-out" : "source-over";
  ctx.fillStyle = BRUSH_COLOR;
  ctx.strokeStyle = BRUSH_COLOR;
  ctx.lineWidth = size;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
}

function drawSegment(
  ctx: CanvasRenderingContext2D,
  from: Point,
  to: Point,
  size: number,
  erase: boolean
): void {
  ctx.save();
  configureBrush(ctx, size, erase);
  if (from.x === to.x && from.y === to.y) {
    ctx.beginPath();
    ctx.arc(to.x, to.y, size / 2, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.beginPath();
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(to.x, to.y);
    ctx.stroke();
  }
  ctx.restore();
}

function drawStroke(ctx: CanvasRenderingContext2D, stroke: Stroke): void {
  if (stroke.points.length === 0) return;
  ctx.save();
  configureBrush(ctx, stroke.size, stroke.erase);
  if (stroke.points.length === 1) {
    const point = stroke.points[0];
    ctx.beginPath();
    ctx.arc(point.x, point.y, stroke.size / 2, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.beginPath();
    ctx.moveTo(stroke.points[0].x, stroke.points[0].y);
    for (let index = 1; index < stroke.points.length; index += 1) {
      ctx.lineTo(stroke.points[index].x, stroke.points[index].y);
    }
    ctx.stroke();
  }
  ctx.restore();
}

function pointFromClient(
  canvas: HTMLCanvasElement,
  clientX: number,
  clientY: number
): Point {
  const rect = canvas.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return { x: 0, y: 0 };
  const x = ((clientX - rect.left) / rect.width) * canvas.width;
  const y = ((clientY - rect.top) / rect.height) * canvas.height;
  return {
    x: Math.min(canvas.width, Math.max(0, x)),
    y: Math.min(canvas.height, Math.max(0, y)),
  };
}

function canvasToBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("PNG encoding failed"));
    }, "image/png");
  });
}

export function MaskEditorModal({
  toolId,
  field,
  sourceField,
  onClose,
}: MaskEditorModalProps) {
  const { getFile, setFile, toast, t } = useWorkspace();
  const sourceMeta = getFile(toolId, sourceField);
  const sourceUrl = sourceMeta?.blobUrl || sourceMeta?.thumbnailUrl || "";
  const initialMaskUrlRef = useRef<string | undefined>(
    getFile(toolId, field.name)?.blobUrl
  );

  const maskCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const baseCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const baseLoadedRef = useRef(false);
  const baseClearedRef = useRef(false);
  const strokesRef = useRef<Stroke[]>([]);
  const historyRef = useRef<MaskState[]>([]);
  const activeStrokeRef = useRef<Stroke | null>(null);
  const drawingRef = useRef<{ pointerId: number; last: Point } | null>(null);
  const hasContentRef = useRef(false);
  const loadTokenRef = useRef(0);

  const [natural, setNatural] = useState<ImageDimensions | null>(null);
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [ready, setReady] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<"brush" | "eraser">("brush");
  const [brushSize, setBrushSize] = useState(40);
  const [canUndo, setCanUndo] = useState(false);
  const [hasContent, setHasContent] = useState(false);
  const [uploading, setUploading] = useState(false);

  const updateHasContent = useCallback((value: boolean) => {
    hasContentRef.current = value;
    setHasContent(value);
  }, []);

  const renderMask = useCallback(() => {
    const canvas = maskCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const base = baseCanvasRef.current;
    if (base && baseLoadedRef.current && !baseClearedRef.current) {
      ctx.drawImage(base, 0, 0);
    }
    for (const stroke of strokesRef.current) {
      drawStroke(ctx, stroke);
    }
    ctx.restore();
  }, []);

  const loadExistingMask = useCallback(
    (url: string, width: number, height: number, token: number) => {
      const image = new Image();
      image.onload = () => {
        if (token !== loadTokenRef.current) return;
        const base = baseCanvasRef.current;
        if (!base) return;
        const temp = document.createElement("canvas");
        temp.width = width;
        temp.height = height;
        const tempCtx = temp.getContext("2d", { willReadFrequently: true });
        if (!tempCtx) return;
        tempCtx.drawImage(image, 0, 0, width, height);
        let hasWhite = false;
        try {
          const pixels = tempCtx.getImageData(0, 0, width, height);
          const data = pixels.data;
          for (let index = 0; index < data.length; index += 4) {
            const luminance =
              0.299 * data[index] +
              0.587 * data[index + 1] +
              0.114 * data[index + 2];
            const white = data[index + 3] > 0 && luminance >= 128;
            if (white) hasWhite = true;
            data[index] = 255;
            data[index + 1] = 255;
            data[index + 2] = 255;
            data[index + 3] = white ? 255 : 0;
          }
          tempCtx.putImageData(pixels, 0, 0);
        } catch {
          return;
        }
        const baseCtx = base.getContext("2d");
        if (!baseCtx) return;
        baseCtx.clearRect(0, 0, width, height);
        baseCtx.drawImage(temp, 0, 0);
        baseLoadedRef.current = true;
        baseClearedRef.current = false;
        strokesRef.current = [];
        historyRef.current = [];
        renderMask();
        setCanUndo(false);
        updateHasContent(hasWhite);
      };
      image.src = url;
    },
    [renderMask, updateHasContent]
  );

  useEffect(() => {
    let cancelled = false;
    const token = ++loadTokenRef.current;
    if (!sourceUrl) {
      setReady(false);
      setNatural(null);
      setLoadError(t("Upload the original image first."));
      return;
    }
    setReady(false);
    setNatural(null);
    setLoadError(null);
    setError(null);
    const image = new Image();
    image.onload = () => {
      if (cancelled) return;
      const width = image.naturalWidth;
      const height = image.naturalHeight;
      if (!width || !height) {
        setLoadError(t("Could not load the original image."));
        return;
      }
      const canvas = maskCanvasRef.current;
      if (!canvas) return;
      canvas.width = width;
      canvas.height = height;
      const base = document.createElement("canvas");
      base.width = width;
      base.height = height;
      baseCanvasRef.current = base;
      baseLoadedRef.current = false;
      baseClearedRef.current = false;
      strokesRef.current = [];
      historyRef.current = [];
      activeStrokeRef.current = null;
      drawingRef.current = null;
      updateHasContent(false);
      setCanUndo(false);
      setBrushSize(Math.max(12, Math.round(Math.min(width, height) * 0.04)));
      setNatural({ w: width, h: height });
      setReady(true);
      const existingUrl = initialMaskUrlRef.current;
      if (existingUrl) loadExistingMask(existingUrl, width, height, token);
    };
    image.onerror = () => {
      if (!cancelled) setLoadError(t("Could not load the original image."));
    };
    image.src = sourceUrl;
    return () => {
      cancelled = true;
    };
  }, [sourceUrl, loadExistingMask, updateHasContent, t]);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !natural) return;
    const update = () => {
      const availableWidth = Math.max(1, stage.clientWidth - 32);
      const availableHeight = Math.max(1, stage.clientHeight - 32);
      const scale = Math.min(
        availableWidth / natural.w,
        availableHeight / natural.h
      );
      setBox({
        width: Math.max(1, Math.floor(natural.w * scale)),
        height: Math.max(1, Math.floor(natural.h * scale)),
      });
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(stage);
    return () => observer.disconnect();
  }, [natural]);

  const requestClose = useCallback(() => {
    if (!uploading) onClose();
  }, [uploading, onClose]);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") requestClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previousOverflow;
    };
  }, [requestClose]);

  const onPointerDown = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (!ready || uploading) return;
    if (event.pointerType === "mouse" && event.button !== 0) return;
    if (mode === "eraser" && !hasContentRef.current) return;
    const canvas = maskCanvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    event.preventDefault();
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch {
      /* pointer capture is optional */
    }
    const point = pointFromClient(canvas, event.clientX, event.clientY);
    const stroke: Stroke = {
      erase: mode === "eraser",
      size: brushSize,
      points: [point],
    };
    activeStrokeRef.current = stroke;
    drawingRef.current = { pointerId: event.pointerId, last: point };
    drawSegment(ctx, point, point, stroke.size, stroke.erase);
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const active = drawingRef.current;
    const stroke = activeStrokeRef.current;
    if (!active || active.pointerId !== event.pointerId || !stroke) return;
    const canvas = maskCanvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    event.preventDefault();
    const native = event.nativeEvent;
    const coalesced =
      typeof native.getCoalescedEvents === "function"
        ? native.getCoalescedEvents()
        : [];
    const samples = coalesced.length > 0 ? coalesced : [native];
    for (const sample of samples) {
      const point = pointFromClient(canvas, sample.clientX, sample.clientY);
      const last = active.last;
      if (point.x === last.x && point.y === last.y) continue;
      drawSegment(ctx, last, point, stroke.size, stroke.erase);
      stroke.points.push(point);
      active.last = point;
    }
  };

  const finishStroke = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const active = drawingRef.current;
    if (!active || active.pointerId !== event.pointerId) return;
    const canvas = maskCanvasRef.current;
    if (canvas?.hasPointerCapture?.(event.pointerId)) {
      try {
        canvas.releasePointerCapture(event.pointerId);
      } catch {
        /* ignore */
      }
    }
    const stroke = activeStrokeRef.current;
    activeStrokeRef.current = null;
    drawingRef.current = null;
    if (!stroke || stroke.points.length === 0) return;
    historyRef.current.push({
      strokes: [...strokesRef.current],
      baseCleared: baseClearedRef.current,
    });
    if (historyRef.current.length > 50) historyRef.current.shift();
    strokesRef.current = [...strokesRef.current, stroke];
    setCanUndo(true);
    updateHasContent(true);
  };

  const undo = () => {
    if (uploading) return;
    const previous = historyRef.current.pop();
    if (!previous) return;
    strokesRef.current = previous.strokes;
    baseClearedRef.current = previous.baseCleared;
    renderMask();
    setCanUndo(historyRef.current.length > 0);
    updateHasContent(
      (baseLoadedRef.current && !baseClearedRef.current) ||
        strokesRef.current.length > 0
    );
  };

  const clearMask = () => {
    if (uploading) return;
    const hasAny =
      (baseLoadedRef.current && !baseClearedRef.current) ||
      strokesRef.current.length > 0;
    if (!hasAny) return;
    historyRef.current.push({
      strokes: [...strokesRef.current],
      baseCleared: baseClearedRef.current,
    });
    if (historyRef.current.length > 50) historyRef.current.shift();
    strokesRef.current = [];
    baseClearedRef.current = true;
    renderMask();
    setCanUndo(true);
    updateHasContent(false);
  };

  const applyMask = async () => {
    if (!ready || uploading) return;
    const canvas = maskCanvasRef.current;
    if (!canvas || !canvas.width || !canvas.height) return;
    const maskCtx = canvas.getContext("2d", { willReadFrequently: true });
    if (!maskCtx) return;
    const width = canvas.width;
    const height = canvas.height;
    let painted: ImageData;
    try {
      painted = maskCtx.getImageData(0, 0, width, height);
    } catch {
      setError(t("Could not read the mask."));
      return;
    }
    const output = document.createElement("canvas");
    output.width = width;
    output.height = height;
    const outputCtx = output.getContext("2d");
    if (!outputCtx) return;
    const binary = outputCtx.createImageData(width, height);
    const source = painted.data;
    const target = binary.data;
    let whiteCount = 0;
    for (let index = 0; index < source.length; index += 4) {
      const white = source[index + 3] >= 128;
      if (white) whiteCount += 1;
      const value = white ? 255 : 0;
      target[index] = value;
      target[index + 1] = value;
      target[index + 2] = value;
      target[index + 3] = 255;
    }
    if (whiteCount === 0) {
      toast(t("Paint at least one area before applying."), "info");
      return;
    }
    outputCtx.putImageData(binary, 0, 0);
    setUploading(true);
    setError(null);
    try {
      const blob = await canvasToBlob(output);
      const baseName =
        (sourceMeta?.name || "image").replace(/\.[^.]+$/, "") || "image";
      const result = await api.upload(blob, `${baseName}-mask.png`, {
        toolId,
        fieldName: field.name,
      });
      const previous = getFile(toolId, field.name);
      const blobUrl = URL.createObjectURL(blob);
      if (previous?.blobUrl?.startsWith("blob:")) {
        URL.revokeObjectURL(previous.blobUrl);
      }
      setFile(toolId, field.name, {
        path: result.path,
        name: result.name,
        size: result.size,
        blobUrl,
        analysis: result.analysis,
      });
      toast(t("Mask created."), "ok");
      setUploading(false);
      onClose();
    } catch (err) {
      setError(
        t("Could not apply the mask: {error}", {
          error: err instanceof Error ? err.message : String(err),
        })
      );
      setUploading(false);
    }
  };

  const maxBrush = natural
    ? Math.max(100, Math.round(Math.max(natural.w, natural.h) * 0.25))
    : 200;
  const showLoading = !loadError && (!ready || box.width === 0);
  const imageStyle: CSSProperties =
    natural && box.width > 0
      ? { width: box.width, height: box.height }
      : { width: 0, height: 0, visibility: "hidden" };

  const modal = (
    <div
      className="modal-backdrop mask-editor-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) requestClose();
      }}
    >
      <div
        className="mask-editor-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="mask-editor-title"
      >
        <header className="mask-editor-head">
          <div className="mask-editor-title">
            <span className="mask-editor-title-icon" aria-hidden="true">
              <Brush size={18} />
            </span>
            <div>
              <h2 id="mask-editor-title">{t("Mask editor")}</h2>
              <p>
                {t(
                  "Paint the areas to regenerate. The preview shows white at 10% opacity; the exported mask is black and white."
                )}
              </p>
            </div>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={requestClose}
            disabled={uploading}
            title={t("Close (Esc)")}
            aria-label={t("Close")}
          >
            <X size={17} />
          </button>
        </header>

        <div className="mask-editor-toolbar">
          <div className="mask-editor-tools">
            <button
              type="button"
              className={`btn subtle small mask-editor-tool${mode === "brush" ? " active" : ""}`}
              aria-pressed={mode === "brush"}
              onClick={() => setMode("brush")}
              disabled={!ready || uploading}
              title={t("Brush")}
            >
              <Brush size={14} />
              {t("Brush")}
            </button>
            <button
              type="button"
              className={`btn subtle small mask-editor-tool${mode === "eraser" ? " active" : ""}`}
              aria-pressed={mode === "eraser"}
              onClick={() => setMode("eraser")}
              disabled={!ready || uploading}
              title={t("Eraser")}
            >
              <Eraser size={14} />
              {t("Eraser")}
            </button>
            <label className="mask-editor-size">
              <span>{t("Brush size")}</span>
              <input
                type="range"
                min={2}
                max={maxBrush}
                step={1}
                value={Math.min(brushSize, maxBrush)}
                onChange={(event) => setBrushSize(Number(event.target.value))}
                disabled={!ready || uploading}
                aria-label={t("Brush size")}
              />
              <span className="mask-editor-size-value">
                {Math.round(brushSize)}px
              </span>
            </label>
          </div>
          <div className="mask-editor-tools">
            <button
              type="button"
              className="btn subtle small"
              onClick={undo}
              disabled={!canUndo || uploading}
              title={t("Undo last stroke")}
            >
              <RotateCcw size={14} />
              {t("Undo")}
            </button>
            <button
              type="button"
              className="btn subtle small"
              onClick={clearMask}
              disabled={!hasContent || uploading}
              title={t("Clear mask")}
            >
              <Trash2 size={14} />
              {t("Clear")}
            </button>
          </div>
        </div>

        <div ref={stageRef} className="mask-editor-stage">
          <div className="mask-editor-image" style={imageStyle}>
            {sourceUrl && (
              <img
                src={sourceUrl}
                alt={sourceMeta?.name || t("Original image")}
                draggable={false}
              />
            )}
            <canvas
              ref={maskCanvasRef}
              className="mask-editor-overlay"
              aria-label={t("Mask canvas")}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={finishStroke}
              onPointerCancel={finishStroke}
            />
          </div>
          {loadError ? (
            <div className="mask-editor-message" role="alert">
              {loadError}
            </div>
          ) : showLoading ? (
            <div className="mask-editor-message">
              <span className="spinner" /> {t("Loading image…")}
            </div>
          ) : null}
        </div>

        <footer className="mask-editor-foot">
          <span className="mask-editor-error" role="alert">
            {error}
          </span>
          <div className="mask-editor-actions">
            <button
              type="button"
              className="btn subtle"
              onClick={requestClose}
              disabled={uploading}
            >
              {t("Cancel")}
            </button>
            <button
              type="button"
              className="btn primary"
              onClick={() => void applyMask()}
              disabled={!ready || uploading || !hasContent || !!loadError}
            >
              {uploading ? (
                <>
                  <span className="spinner" /> {t("Sending…")}
                </>
              ) : (
                <>
                  <Check size={15} /> {t("Apply mask")}
                </>
              )}
            </button>
          </div>
        </footer>
      </div>
    </div>
  );

  return createPortal(modal, document.body);
}
