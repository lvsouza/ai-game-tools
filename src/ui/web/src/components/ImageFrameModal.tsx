import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { createPortal } from "react-dom";
import {
  Check,
  Crop,
  FlipHorizontal,
  FlipVertical,
  RotateCcw,
  RotateCw,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import type { ToolField } from "../types";
import {
  canvasToBlob,
  clamp,
  frameDimension,
  loadImageUrl,
  revokeBlobUrl,
} from "../utils/imageCanvas";

interface ImageFrameModalProps {
  toolId: string;
  field: ToolField;
  onClose: () => void;
}

interface CropRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

const ASPECTS = ["free", "original", "1:1", "3:4", "4:3", "9:16", "16:9"] as const;
type AspectValue = (typeof ASPECTS)[number];

const MIN_CROP = 0.04;
const FULL_CROP: CropRect = { x: 0, y: 0, w: 1, h: 1 };

function aspectRatioFor(value: AspectValue, rotatedWidth: number, rotatedHeight: number): number | null {
  if (value === "free") return null;
  if (value === "original") return rotatedWidth / rotatedHeight;
  const [w, h] = value.split(":").map(Number);
  return w / h;
}

function drawTransformedImage(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  rotation: number,
  flipH: boolean,
  flipV: boolean,
  width: number,
  height: number
): void {
  ctx.save();
  ctx.translate(width / 2, height / 2);
  ctx.rotate((rotation * Math.PI) / 180);
  ctx.scale(flipH ? -1 : 1, flipV ? -1 : 1);
  ctx.drawImage(
    image,
    -image.naturalWidth / 2,
    -image.naturalHeight / 2
  );
  ctx.restore();
}

function resizeFreeCrop(
  start: CropRect,
  handle: string,
  dx: number,
  dy: number
): CropRect {
  let left = start.x;
  let top = start.y;
  let right = start.x + start.w;
  let bottom = start.y + start.h;
  if (handle.includes("w")) left = clamp(start.x + dx, 0, right - MIN_CROP);
  if (handle.includes("e")) right = clamp(start.x + start.w + dx, left + MIN_CROP, 1);
  if (handle.includes("n")) top = clamp(start.y + dy, 0, bottom - MIN_CROP);
  if (handle.includes("s")) bottom = clamp(start.y + start.h + dy, top + MIN_CROP, 1);
  return { x: left, y: top, w: right - left, h: bottom - top };
}

function resizeRatioCrop(
  start: CropRect,
  handle: string,
  dx: number,
  dy: number,
  ratio: number
): CropRect {
  const anchorX = handle.includes("w") ? start.x + start.w : start.x;
  const anchorY = handle.includes("n") ? start.y + start.h : start.y;
  const movingX = (handle.includes("w") ? start.x : start.x + start.w) + dx;
  const movingY = (handle.includes("n") ? start.y : start.y + start.h) + dy;
  let width = handle.includes("w") ? anchorX - movingX : movingX - anchorX;
  let height = handle.includes("n") ? anchorY - movingY : movingY - anchorY;
  width = Math.max(MIN_CROP, width);
  height = Math.max(MIN_CROP, height);
  if (width / height > ratio) height = width / ratio;
  else width = height * ratio;
  const maxWidth = handle.includes("w") ? anchorX : 1 - anchorX;
  const maxHeight = handle.includes("n") ? anchorY : 1 - anchorY;
  if (width > maxWidth) {
    width = Math.max(MIN_CROP, maxWidth);
    height = width / ratio;
  }
  if (height > maxHeight) {
    height = Math.max(MIN_CROP, maxHeight);
    width = height * ratio;
  }
  width = Math.min(width, maxWidth);
  height = Math.min(height, maxHeight);
  return {
    x: handle.includes("w") ? anchorX - width : anchorX,
    y: handle.includes("n") ? anchorY - height : anchorY,
    w: width,
    h: height,
  };
}

export function ImageFrameModal({ toolId, field, onClose }: ImageFrameModalProps) {
  const {
    config,
    getFile,
    setFile,
    setValue,
    toast,
    t,
  } = useWorkspace();
  const sourceMeta = getFile(toolId, field.name);
  const sourceUrl = sourceMeta?.blobUrl || sourceMeta?.thumbnailUrl || "";

  const previewRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const imageBoxRef = useRef<HTMLDivElement | null>(null);

  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [loading, setLoading] = useState(Boolean(sourceUrl));
  const [loadError, setLoadError] = useState<string | null>(
    sourceUrl ? null : t("Upload an image first.")
  );
  const [error, setError] = useState<string | null>(null);
  const [rotation, setRotation] = useState(0);
  const [flipH, setFlipH] = useState(false);
  const [flipV, setFlipV] = useState(false);
  const [aspect, setAspect] = useState<AspectValue>("free");
  const [crop, setCrop] = useState<CropRect>(FULL_CROP);
  const [outputWidth, setOutputWidth] = useState(0);
  const [outputHeight, setOutputHeight] = useState(0);
  const [sizeLocked, setSizeLocked] = useState(true);
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [uploading, setUploading] = useState(false);

  const rotatedWidth = image
    ? rotation % 180 === 0
      ? image.naturalWidth
      : image.naturalHeight
    : 0;
  const rotatedHeight = image
    ? rotation % 180 === 0
      ? image.naturalHeight
      : image.naturalWidth
    : 0;

  useEffect(() => {
    let cancelled = false;
    if (!sourceUrl) {
      setLoading(false);
      setImage(null);
      setLoadError(t("Upload an image first."));
      return;
    }
    setLoading(true);
    setLoadError(null);
    setError(null);
    setImage(null);
    setRotation(0);
    setFlipH(false);
    setFlipV(false);
    setAspect("free");
    setCrop(FULL_CROP);
    loadImageUrl(sourceUrl)
      .then((loaded) => {
        if (cancelled) return;
        setImage(loaded);
        setLoading(false);
      })
      .catch(() => {
        if (cancelled) return;
        setLoading(false);
        setLoadError(t("Could not load the image."));
      });
    return () => {
      cancelled = true;
    };
  }, [sourceUrl, t]);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !image) return;
    const update = () => {
      const availableWidth = Math.max(1, stage.clientWidth - 32);
      const availableHeight = Math.max(1, stage.clientHeight - 32);
      const scale = Math.min(
        availableWidth / rotatedWidth,
        availableHeight / rotatedHeight
      );
      setBox({
        width: Math.max(1, Math.floor(rotatedWidth * scale)),
        height: Math.max(1, Math.floor(rotatedHeight * scale)),
      });
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(stage);
    return () => observer.disconnect();
  }, [image, rotatedWidth, rotatedHeight]);

  useEffect(() => {
    const canvas = previewRef.current;
    if (!canvas || !image) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    canvas.width = rotatedWidth;
    canvas.height = rotatedHeight;
    ctx.clearRect(0, 0, rotatedWidth, rotatedHeight);
    drawTransformedImage(ctx, image, rotation, flipH, flipV, rotatedWidth, rotatedHeight);
  }, [image, rotation, flipH, flipV, rotatedWidth, rotatedHeight]);

  useEffect(() => {
    if (!image) return;
    setOutputWidth(frameDimension(crop.w * rotatedWidth));
    setOutputHeight(frameDimension(crop.h * rotatedHeight));
  }, [image, rotation, crop.w, crop.h, rotatedWidth, rotatedHeight]);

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

  const pixelAspect = aspectRatioFor(aspect, rotatedWidth, rotatedHeight);
  const normalizedAspect = pixelAspect ? pixelAspect * (rotatedHeight / rotatedWidth) : null;

  const beginDrag = (
    event: ReactPointerEvent,
    mode: "move" | "resize",
    handle = ""
  ) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    const boxElement = imageBoxRef.current;
    if (!boxElement) return;
    event.preventDefault();
    event.stopPropagation();
    const rect = boxElement.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const startCrop = { ...crop };
    const startX = event.clientX;
    const startY = event.clientY;
    const ratio = normalizedAspect;
    const onMove = (moveEvent: PointerEvent) => {
      const dx = (moveEvent.clientX - startX) / rect.width;
      const dy = (moveEvent.clientY - startY) / rect.height;
      if (mode === "move") {
        setCrop({
          ...startCrop,
          x: clamp(startCrop.x + dx, 0, 1 - startCrop.w),
          y: clamp(startCrop.y + dy, 0, 1 - startCrop.h),
        });
      } else if (ratio) {
        setCrop(resizeRatioCrop(startCrop, handle, dx, dy, ratio));
      } else {
        setCrop(resizeFreeCrop(startCrop, handle, dx, dy));
      }
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  const selectAspect = (value: AspectValue) => {
    setAspect(value);
    if (!image || value === "free") return;
    const ratio = aspectRatioFor(value, rotatedWidth, rotatedHeight);
    if (!ratio) return;
    const normalized = ratio * (rotatedHeight / rotatedWidth);
    let width = 1;
    let height = width / normalized;
    if (height > 1) {
      height = 1;
      width = height * normalized;
    }
    setCrop({
      x: (1 - width) / 2,
      y: (1 - height) / 2,
      w: width,
      h: height,
    });
  };

  const rotate = (delta: number) => {
    setRotation((current) => (current + delta + 360) % 360);
    setAspect("free");
    setCrop(FULL_CROP);
  };

  const updateOutputWidth = (raw: number) => {
    if (!image) return;
    const width = frameDimension(raw || 0);
    setOutputWidth(width);
    if (sizeLocked) {
      const cropWidth = Math.max(1, crop.w * rotatedWidth);
      const cropHeight = Math.max(1, crop.h * rotatedHeight);
      setOutputHeight(frameDimension(width * (cropHeight / cropWidth)));
    }
  };

  const updateOutputHeight = (raw: number) => {
    if (!image) return;
    const height = frameDimension(raw || 0);
    setOutputHeight(height);
    if (sizeLocked) {
      const cropWidth = Math.max(1, crop.w * rotatedWidth);
      const cropHeight = Math.max(1, crop.h * rotatedHeight);
      setOutputWidth(frameDimension(height * (cropWidth / cropHeight)));
    }
  };

  const clearInvalidatedMasks = () => {
    const toolFields = config?.tools?.[toolId]?.fields || [];
    const names = new Set<string>();
    for (const other of toolFields) {
      if (other.name === "mask" || other.mask_source_field === field.name) {
        names.add(other.name);
      }
    }
    let cleared = false;
    for (const name of names) {
      const current = getFile(toolId, name);
      if (!current) continue;
      revokeBlobUrl(current.blobUrl);
      setFile(toolId, name, null);
      cleared = true;
    }
    if (cleared) {
      toast(t("Existing mask cleared because the image geometry changed."), "info");
    }
  };

  const apply = async () => {
    if (!image || !sourceUrl || uploading) return;
    const outWidth = frameDimension(outputWidth);
    const outHeight = frameDimension(outputHeight);
    const transformed = document.createElement("canvas");
    transformed.width = rotatedWidth;
    transformed.height = rotatedHeight;
    const transformedCtx = transformed.getContext("2d");
    if (!transformedCtx) return;
    drawTransformedImage(
      transformedCtx,
      image,
      rotation,
      flipH,
      flipV,
      rotatedWidth,
      rotatedHeight
    );
    const output = document.createElement("canvas");
    output.width = outWidth;
    output.height = outHeight;
    const outputCtx = output.getContext("2d");
    if (!outputCtx) return;
    outputCtx.imageSmoothingEnabled = true;
    outputCtx.imageSmoothingQuality = "high";
    outputCtx.drawImage(
      transformed,
      crop.x * rotatedWidth,
      crop.y * rotatedHeight,
      crop.w * rotatedWidth,
      crop.h * rotatedHeight,
      0,
      0,
      outWidth,
      outHeight
    );
    setUploading(true);
    setError(null);
    try {
      const blob = await canvasToBlob(output);
      const baseName =
        (sourceMeta?.name || "image").replace(/\.[^.]+$/, "") || "image";
      const result = await api.upload(blob, `${baseName}-framed.png`, {
        toolId,
        fieldName: field.name,
      });
      const previous = getFile(toolId, field.name);
      const blobUrl = URL.createObjectURL(blob);
      revokeBlobUrl(previous?.blobUrl);
      setFile(toolId, field.name, {
        path: result.path,
        name: result.name,
        size: result.size,
        blobUrl,
        analysis: result.analysis,
      });
      for (const name of field.sync_size_fields || []) {
        if (name === "width") setValue(toolId, name, outWidth);
        else if (name === "height") setValue(toolId, name, outHeight);
      }
      clearInvalidatedMasks();
      toast(t("Image framed."), "ok");
      setUploading(false);
      onClose();
    } catch (err) {
      setError(
        t("Could not apply the frame: {error}", {
          error: err instanceof Error ? err.message : String(err),
        })
      );
      setUploading(false);
    }
  };

  const imageStyle: CSSProperties =
    image && box.width > 0
      ? { width: box.width, height: box.height }
      : { width: 0, height: 0, visibility: "hidden" };
  const showLoading = !loadError && (loading || !image || box.width === 0);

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
        aria-labelledby="image-frame-title"
      >
        <header className="mask-editor-head">
          <div className="mask-editor-title">
            <span className="mask-editor-title-icon" aria-hidden="true">
              <Crop size={18} />
            </span>
            <div>
              <h2 id="image-frame-title">{t("Frame image")}</h2>
              <p>
                {t("Crop, rotate, flip and resize the image before editing.")}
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

        <div className="mask-editor-toolbar image-frame-toolbar">
          <div className="mask-editor-tools">
            <button
              type="button"
              className="btn subtle small"
              onClick={() => rotate(-90)}
              disabled={!image || uploading}
              title={t("Rotate left")}
            >
              <RotateCcw size={14} />
            </button>
            <button
              type="button"
              className="btn subtle small"
              onClick={() => rotate(90)}
              disabled={!image || uploading}
              title={t("Rotate right")}
            >
              <RotateCw size={14} />
            </button>
            <button
              type="button"
              className={`btn subtle small${flipH ? " active" : ""}`}
              onClick={() => setFlipH((value) => !value)}
              disabled={!image || uploading}
              title={t("Flip horizontally")}
              aria-pressed={flipH}
            >
              <FlipHorizontal size={14} />
            </button>
            <button
              type="button"
              className={`btn subtle small${flipV ? " active" : ""}`}
              onClick={() => setFlipV((value) => !value)}
              disabled={!image || uploading}
              title={t("Flip vertically")}
              aria-pressed={flipV}
            >
              <FlipVertical size={14} />
            </button>
            <button
              type="button"
              className="btn subtle small"
              onClick={() => {
                setRotation(0);
                setFlipH(false);
                setFlipV(false);
                setAspect("free");
                setCrop(FULL_CROP);
              }}
              disabled={!image || uploading}
              title={t("Reset")}
            >
              {t("Reset")}
            </button>
          </div>
          <div className="image-frame-aspects" role="group" aria-label={t("Aspect ratio")}>
            {ASPECTS.map((value) => (
              <button
                key={value}
                type="button"
                className={`btn subtle small image-frame-aspect${aspect === value ? " active" : ""}`}
                onClick={() => selectAspect(value)}
                disabled={!image || uploading}
                aria-pressed={aspect === value}
              >
                {value === "free" ? t("Free") : value === "original" ? t("Original") : value}
              </button>
            ))}
          </div>
        </div>

        <div className="image-frame-options">
          <label className="image-frame-size-field">
            <span>{t("Output width")}</span>
            <input
              type="number"
              min={256}
              max={2048}
              step={16}
              value={outputWidth}
              disabled={!image || uploading}
              onChange={(event) => updateOutputWidth(Number(event.target.value))}
            />
          </label>
          <label className="image-frame-size-field">
            <span>{t("Output height")}</span>
            <input
              type="number"
              min={256}
              max={2048}
              step={16}
              value={outputHeight}
              disabled={!image || uploading}
              onChange={(event) => updateOutputHeight(Number(event.target.value))}
            />
          </label>
          <label className="image-frame-lock">
            <input
              type="checkbox"
              checked={sizeLocked}
              disabled={!image || uploading}
              onChange={(event) => setSizeLocked(event.target.checked)}
            />
            <span>{t("Keep proportions")}</span>
          </label>
          {image && (
            <span className="image-frame-current">
              {t("Original: {width}×{height}", {
                width: image.naturalWidth,
                height: image.naturalHeight,
              })}
            </span>
          )}
        </div>

        <div ref={stageRef} className="mask-editor-stage">
          <div
            ref={imageBoxRef}
            className="mask-editor-image image-frame-image"
            style={imageStyle}
          >
            <canvas ref={previewRef} className="image-frame-preview" />
            {image && (
              <div
                className="image-frame-crop"
                style={{
                  left: `${crop.x * 100}%`,
                  top: `${crop.y * 100}%`,
                  width: `${crop.w * 100}%`,
                  height: `${crop.h * 100}%`,
                }}
                onPointerDown={(event) => beginDrag(event, "move")}
              >
                {(["nw", "ne", "sw", "se"] as const).map((handle) => (
                  <span
                    key={handle}
                    className={`image-frame-handle ${handle}`}
                    onPointerDown={(event) => beginDrag(event, "resize", handle)}
                  />
                ))}
              </div>
            )}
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
              onClick={() => void apply()}
              disabled={!image || uploading || !!loadError}
            >
              {uploading ? (
                <>
                  <span className="spinner" /> {t("Sending…")}
                </>
              ) : (
                <>
                  <Check size={15} /> {t("Apply frame")}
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
