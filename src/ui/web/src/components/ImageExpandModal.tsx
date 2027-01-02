import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";
import { Check, Expand, X } from "lucide-react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import type { ToolField } from "../types";
import {
  canvasToBlob,
  loadImageUrl,
  revokeBlobUrl,
} from "../utils/imageCanvas";

interface ImageExpandModalProps {
  toolId: string;
  field: ToolField;
  maskField: string;
  onClose: () => void;
}

interface Margins {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

const MAX_SIDE = 2048;
const MIN_SIDE = 256;
const ASPECTS = ["free", "original", "1:1", "3:4", "4:3", "9:16", "16:9"] as const;
type AspectValue = (typeof ASPECTS)[number];

const ZERO_MARGINS: Margins = { left: 0, right: 0, top: 0, bottom: 0 };

function snapUp16(value: number): number {
  return Math.max(16, Math.ceil(value / 16) * 16);
}

function aspectTarget(value: AspectValue): number | null {
  if (value === "free" || value === "original") return null;
  const [width, height] = value.split(":").map(Number);
  return width / height;
}

function drawSlice(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  sx: number,
  sy: number,
  sw: number,
  sh: number,
  dx: number,
  dy: number,
  dw: number,
  dh: number
): void {
  if (sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0) return;
  ctx.drawImage(image, sx, sy, sw, sh, dx, dy, dw, dh);
}

function drawExpandedImage(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  outWidth: number,
  outHeight: number,
  offsetX: number,
  offsetY: number
): void {
  const width = image.naturalWidth;
  const height = image.naturalHeight;
  // Extend the edge pixels into the new margins so the model starts from a
  // plausible continuation instead of a hard seam.
  drawSlice(ctx, image, 0, 0, 1, 1, 0, 0, offsetX, offsetY);
  drawSlice(ctx, image, width - 1, 0, 1, 1, offsetX + width, 0, outWidth - offsetX - width, offsetY);
  drawSlice(ctx, image, 0, height - 1, 1, 1, 0, offsetY + height, offsetX, outHeight - offsetY - height);
  drawSlice(ctx, image, width - 1, height - 1, 1, 1, offsetX + width, offsetY + height, outWidth - offsetX - width, outHeight - offsetY - height);
  drawSlice(ctx, image, 0, 0, 1, height, 0, offsetY, offsetX, height);
  drawSlice(ctx, image, width - 1, 0, 1, height, offsetX + width, offsetY, outWidth - offsetX - width, height);
  drawSlice(ctx, image, 0, 0, width, 1, offsetX, 0, width, offsetY);
  drawSlice(ctx, image, 0, height - 1, width, 1, offsetX, offsetY + height, width, outHeight - offsetY - height);
  ctx.drawImage(image, offsetX, offsetY, width, height);
}

export function ImageExpandModal({
  toolId,
  field,
  maskField,
  onClose,
}: ImageExpandModalProps) {
  const { getFile, setFile, setValue, toast, t } = useWorkspace();
  const sourceMeta = getFile(toolId, field.name);
  const sourceUrl = sourceMeta?.blobUrl || sourceMeta?.thumbnailUrl || "";
  const existingMask = getFile(toolId, maskField);

  const previewRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [loading, setLoading] = useState(Boolean(sourceUrl));
  const [loadError, setLoadError] = useState<string | null>(
    sourceUrl ? null : t("Upload an image first.")
  );
  const [error, setError] = useState<string | null>(null);
  const [margins, setMargins] = useState<Margins>(ZERO_MARGINS);
  const [aspect, setAspect] = useState<AspectValue>("free");
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [uploading, setUploading] = useState(false);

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
    setMargins(ZERO_MARGINS);
    setAspect("free");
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

  const naturalWidth = image?.naturalWidth || 0;
  const naturalHeight = image?.naturalHeight || 0;
  const naturalFits = naturalWidth > 0 && naturalHeight > 0 && naturalWidth <= MAX_SIDE && naturalHeight <= MAX_SIDE;
  const rawWidth = naturalWidth + Math.max(0, margins.left) + Math.max(0, margins.right);
  const rawHeight = naturalHeight + Math.max(0, margins.top) + Math.max(0, margins.bottom);
  const outputWidth = naturalWidth
    ? Math.min(MAX_SIDE, Math.max(MIN_SIDE, snapUp16(rawWidth)))
    : 0;
  const outputHeight = naturalHeight
    ? Math.min(MAX_SIDE, Math.max(MIN_SIDE, snapUp16(rawHeight)))
    : 0;
  const extraWidth = outputWidth - rawWidth;
  const extraHeight = outputHeight - rawHeight;
  const offsetX = naturalWidth
    ? Math.max(0, Math.floor(margins.left + extraWidth / 2))
    : 0;
  const offsetY = naturalHeight
    ? Math.max(0, Math.floor(margins.top + extraHeight / 2))
    : 0;
  const hasExpansion =
    naturalWidth > 0 &&
    (offsetX > 0 ||
      offsetY > 0 ||
      offsetX + naturalWidth < outputWidth ||
      offsetY + naturalHeight < outputHeight);
  const valid = naturalFits && outputWidth >= naturalWidth && outputHeight >= naturalHeight && hasExpansion;

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !image || !outputWidth || !outputHeight) return;
    const update = () => {
      const availableWidth = Math.max(1, stage.clientWidth - 32);
      const availableHeight = Math.max(1, stage.clientHeight - 32);
      const scale = Math.min(
        availableWidth / outputWidth,
        availableHeight / outputHeight
      );
      setBox({
        width: Math.max(1, Math.floor(outputWidth * scale)),
        height: Math.max(1, Math.floor(outputHeight * scale)),
      });
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(stage);
    return () => observer.disconnect();
  }, [image, outputWidth, outputHeight]);

  useEffect(() => {
    const canvas = previewRef.current;
    if (!canvas || !image || !outputWidth || !outputHeight) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    canvas.width = outputWidth;
    canvas.height = outputHeight;
    ctx.clearRect(0, 0, outputWidth, outputHeight);
    drawExpandedImage(ctx, image, outputWidth, outputHeight, offsetX, offsetY);
    ctx.save();
    ctx.globalAlpha = 0.1;
    ctx.fillStyle = "#ffffff";
    if (offsetX > 0) ctx.fillRect(0, 0, offsetX, outputHeight);
    if (offsetX + naturalWidth < outputWidth) {
      ctx.fillRect(offsetX + naturalWidth, 0, outputWidth - offsetX - naturalWidth, outputHeight);
    }
    if (offsetY > 0) {
      ctx.fillRect(offsetX, 0, naturalWidth, offsetY);
    }
    if (offsetY + naturalHeight < outputHeight) {
      ctx.fillRect(offsetX, offsetY + naturalHeight, naturalWidth, outputHeight - offsetY - naturalHeight);
    }
    ctx.restore();
  }, [image, outputWidth, outputHeight, offsetX, offsetY, naturalWidth, naturalHeight]);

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

  const setMargin = (side: keyof Margins, raw: number) => {
    if (!image || !naturalFits) return;
    let value = Math.max(0, Math.floor(Number.isFinite(raw) ? raw : 0));
    const next = { ...margins, [side]: value };
    if (side === "left" || side === "right") {
      const maxTotal = Math.max(0, MAX_SIDE - naturalWidth);
      if (next.left + next.right > maxTotal) {
        const other = side === "left" ? next.right : next.left;
        value = Math.max(0, maxTotal - other);
        next[side] = value;
      }
    } else {
      const maxTotal = Math.max(0, MAX_SIDE - naturalHeight);
      if (next.top + next.bottom > maxTotal) {
        const other = side === "top" ? next.bottom : next.top;
        value = Math.max(0, maxTotal - other);
        next[side] = value;
      }
    }
    setMargins(next);
    setAspect("free");
  };

  const selectAspect = (value: AspectValue) => {
    setAspect(value);
    if (!image || !naturalFits) return;
    if (value === "free") return;
    if (value === "original") {
      setMargins(ZERO_MARGINS);
      return;
    }
    const ratio = aspectTarget(value);
    if (!ratio) return;
    const naturalRatio = naturalWidth / naturalHeight;
    const baseWidth = Math.max(MIN_SIDE, snapUp16(naturalWidth));
    const baseHeight = Math.max(MIN_SIDE, snapUp16(naturalHeight));
    let targetWidth: number;
    let targetHeight: number;
    if (ratio >= naturalRatio) {
      targetHeight = naturalHeight;
      targetWidth = targetHeight * ratio;
    } else {
      targetWidth = naturalWidth;
      targetHeight = targetWidth / ratio;
    }
    targetWidth = Math.min(MAX_SIDE, Math.max(baseWidth, snapUp16(targetWidth)));
    targetHeight = Math.min(MAX_SIDE, Math.max(baseHeight, snapUp16(targetHeight)));
    const left = Math.max(0, Math.floor((targetWidth - naturalWidth) / 2));
    const right = Math.max(0, targetWidth - naturalWidth - left);
    const top = Math.max(0, Math.floor((targetHeight - naturalHeight) / 2));
    const bottom = Math.max(0, targetHeight - naturalHeight - top);
    setMargins({ left, right, top, bottom });
  };

  const apply = async () => {
    if (!image || !sourceUrl || !valid || uploading) return;
    const expanded = document.createElement("canvas");
    expanded.width = outputWidth;
    expanded.height = outputHeight;
    const expandedCtx = expanded.getContext("2d");
    if (!expandedCtx) return;
    drawExpandedImage(expandedCtx, image, outputWidth, outputHeight, offsetX, offsetY);

    const mask = document.createElement("canvas");
    mask.width = outputWidth;
    mask.height = outputHeight;
    const maskCtx = mask.getContext("2d");
    if (!maskCtx) return;
    maskCtx.fillStyle = "#000000";
    maskCtx.fillRect(0, 0, outputWidth, outputHeight);
    maskCtx.fillStyle = "#ffffff";
    if (offsetX > 0) maskCtx.fillRect(0, 0, offsetX, outputHeight);
    if (offsetX + naturalWidth < outputWidth) {
      maskCtx.fillRect(
        offsetX + naturalWidth,
        0,
        outputWidth - offsetX - naturalWidth,
        outputHeight
      );
    }
    if (offsetY > 0) maskCtx.fillRect(offsetX, 0, naturalWidth, offsetY);
    if (offsetY + naturalHeight < outputHeight) {
      maskCtx.fillRect(
        offsetX,
        offsetY + naturalHeight,
        naturalWidth,
        outputHeight - offsetY - naturalHeight
      );
    }

    setUploading(true);
    setError(null);
    try {
      const baseName =
        (sourceMeta?.name || "image").replace(/\.[^.]+$/, "") || "image";
      const [imageBlob, maskBlob] = await Promise.all([
        canvasToBlob(expanded),
        canvasToBlob(mask),
      ]);
      const expandedResult = await api.upload(
        imageBlob,
        `${baseName}-expanded.png`,
        { toolId, fieldName: field.name }
      );
      const maskResult = await api.upload(
        maskBlob,
        `${baseName}-expanded-mask.png`,
        { toolId, fieldName: maskField }
      );
      const previousImage = getFile(toolId, field.name);
      const previousMask = getFile(toolId, maskField);
      const imageBlobUrl = URL.createObjectURL(imageBlob);
      const maskBlobUrl = URL.createObjectURL(maskBlob);
      revokeBlobUrl(previousImage?.blobUrl);
      revokeBlobUrl(previousMask?.blobUrl);
      setFile(toolId, field.name, {
        path: expandedResult.path,
        name: expandedResult.name,
        size: expandedResult.size,
        blobUrl: imageBlobUrl,
        analysis: expandedResult.analysis,
      });
      setFile(toolId, maskField, {
        path: maskResult.path,
        name: maskResult.name,
        size: maskResult.size,
        blobUrl: maskBlobUrl,
        analysis: maskResult.analysis,
      });
      for (const name of field.sync_size_fields || []) {
        if (name === "width") setValue(toolId, name, outputWidth);
        else if (name === "height") setValue(toolId, name, outputHeight);
      }
      toast(t("Image expanded and mask created."), "ok");
      setUploading(false);
      onClose();
    } catch (err) {
      setError(
        t("Could not expand the image: {error}", {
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

  const marginFields: { key: keyof Margins; label: string }[] = [
    { key: "left", label: t("Left") },
    { key: "right", label: t("Right") },
    { key: "top", label: t("Top") },
    { key: "bottom", label: t("Bottom") },
  ];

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
        aria-labelledby="image-expand-title"
      >
        <header className="mask-editor-head">
          <div className="mask-editor-title">
            <span className="mask-editor-title-icon" aria-hidden="true">
              <Expand size={18} />
            </span>
            <div>
              <h2 id="image-expand-title">{t("Expand image (outpaint)")}</h2>
              <p>
                {t(
                  "Add margins around the image. The new area is marked white in the mask and regenerated by the model; the original is preserved."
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

        <div className="mask-editor-toolbar image-frame-toolbar">
          <div className="mask-editor-tools">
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
            <button
              type="button"
              className="btn subtle small"
              onClick={() => {
                setMargins(ZERO_MARGINS);
                setAspect("original");
              }}
              disabled={!image || uploading}
              title={t("Reset margins")}
            >
              {t("Reset")}
            </button>
          </div>
        </div>

        <div className="image-frame-options image-expand-options">
          {marginFields.map(({ key, label }) => (
            <label className="image-frame-size-field" key={key}>
              <span>{label}</span>
              <input
                type="number"
                min={0}
                max={MAX_SIDE}
                step={16}
                value={margins[key]}
                disabled={!image || uploading}
                onChange={(event) => setMargin(key, Number(event.target.value))}
              />
            </label>
          ))}
          <span className="image-frame-current">
            {image
              ? t("Output: {width}×{height}", {
                  width: outputWidth,
                  height: outputHeight,
                })
              : ""}
          </span>
        </div>

        <div ref={stageRef} className="mask-editor-stage">
          <div
            className="mask-editor-image image-frame-image"
            style={imageStyle}
          >
            <canvas ref={previewRef} className="image-frame-preview" />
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
            {error ||
              (!naturalFits && image
                ? t("Image exceeds the 2048px limit.")
                : !hasExpansion && image
                  ? t("Add margins or choose an aspect ratio to expand.")
                  : existingMask
                    ? t("The current mask will be replaced.")
                    : "")}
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
              disabled={!valid || uploading || !!loadError}
            >
              {uploading ? (
                <>
                  <span className="spinner" /> {t("Sending…")}
                </>
              ) : (
                <>
                  <Check size={15} /> {t("Apply expansion")}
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
