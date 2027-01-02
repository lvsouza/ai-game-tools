import { useCallback, useRef, useState, type MutableRefObject } from "react";
import { api, formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import { useClipboardPaste } from "../hooks/useClipboardPaste";
import { useRemoveBackground } from "../hooks/useRemoveBackground";
import { imageHasTransparency } from "../utils/image";
import { ASSET_DRAG_TYPE, readAssetPayload, type AssetDragPayload } from "../utils/assetDrag";
import { CloudUpload, Crop, Expand, File as FileIcon, Paintbrush, RefreshCw, Trash2 } from "lucide-react";
import type { ToolField, UploadResult } from "../types";
import { FormField } from "./FormControls";
import { MaskEditorModal } from "./MaskEditorModal";
import { ImageFrameModal } from "./ImageFrameModal";
import { ImageExpandModal } from "./ImageExpandModal";

interface UploadAreaProps {
  toolId: string;
  field: ToolField;
  /** Small preview variant for inline file rows. */
  compact?: boolean;
  /** Overrides the button label. */
  label?: string;
  /** Renders a live preview above/beside (image). */
  preview?: boolean;
}

const IMAGE_EXT = /\.(png|jpe?g|gif|webp|avif|bmp)$/i;
const MODEL_EXT = /\.(glb|gltf|fbx|obj)$/i;
const AUDIO_EXT = /\.(wav|wav32|mp3|flac|opus|aac|ogg|m4a)$/i;

function isAudioFile(field: ToolField, filename?: string): boolean {
  const accept = (field.accept || "").toLowerCase();
  if (accept.includes("audio/") || AUDIO_EXT.test(accept)) return true;
  return filename ? AUDIO_EXT.test(filename) : false;
}

/** Custom payload for an asset dragged from the Assets panel. */
export { ASSET_DRAG_TYPE };

/** Drag & drop of an asset from the Assets panel: reuses the original file when possible. */
function useAssetDrop(toolId: string, fieldName: string) {
  const { toast, t } = useWorkspace();
  return async (
    payload: AssetDragPayload,
    apply: (
      meta: { path: string; name: string; size: number; analysis?: UploadResult["analysis"] },
      thumbnail?: string
    ) => Promise<void> | void
  ) => {
    try {
      let result: UploadResult;
      if (payload.jobId) {
        result = await api.attachAsset({
          job_id: payload.jobId,
          artifact: payload.name,
          target_tool: toolId,
          target_field: fieldName,
        });
      } else {
        const response = await fetch(payload.url);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const blob = await response.blob();
        const file = new File([blob], payload.name, {
          type: blob.type || "application/octet-stream",
        });
        result = await api.upload(file, file.name, { toolId, fieldName });
      }
      await apply(result, payload.thumbnail);
      toast(t("{name} applied from the assets panel.", { name: payload.name }), "ok");
    } catch (error) {
      toast(
        t("Failed to use the dragged asset: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    }
  };
}

interface HiddenInputProps {
  inputRef: MutableRefObject<HTMLInputElement | null>;
  accept?: string;
  disabled?: boolean;
  onSelect: (file: File) => void;
}

/**
 * File input kept outside the upload area's render tree identity: defining it
 * at module level avoids remounting the input on every re-render (the app
 * polls jobs constantly), which would lose a selection made while the native
 * file picker is open.
 */
function HiddenInput({ inputRef, accept, disabled, onSelect }: HiddenInputProps) {
  return (
    <input
      ref={inputRef}
      type="file"
      accept={accept}
      hidden
      disabled={disabled}
      onChange={(event) => {
        const file = event.target.files?.[0];
        if (file && !disabled) onSelect(file);
        event.target.value = "";
      }}
    />
  );
}

/** Drag-and-drop upload zone wired to POST /api/upload; also accepts assets dragged from the Assets panel. */
export function UploadArea({ toolId, field, compact, label, preview }: UploadAreaProps) {
  const { getFile, setFile, setValue, toast, formRestoring, t } = useWorkspace();
  const locked = formRestoring;
  const meta = getFile(toolId, field.name);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const controlRef = useRef<HTMLDivElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [phase, setPhase] = useState(() => t("Sending…"));
  const [maskEditorOpen, setMaskEditorOpen] = useState(false);
  const [frameEditorOpen, setFrameEditorOpen] = useState(false);
  const [expandEditorOpen, setExpandEditorOpen] = useState(false);
  const assetDrop = useAssetDrop(toolId, field.name);
  const removeBackground = useRemoveBackground();
  const maskSourceField = field.mask_source_field;
  const maskSourceMeta = maskSourceField ? getFile(toolId, maskSourceField) : undefined;
  const maskSourceUrl = maskSourceMeta?.blobUrl || maskSourceMeta?.thumbnailUrl;
  const maskButton = maskSourceField ? (
    <button
      type="button"
      className="btn subtle small mask-editor-open"
      disabled={locked || !maskSourceUrl}
      title={
        maskSourceUrl
          ? t("Open the mask editor over the original image")
          : t("Upload the original image first.")
      }
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!locked && maskSourceUrl) setMaskEditorOpen(true);
      }}
    >
      <Paintbrush size={14} />
      {meta ? t("Edit mask") : t("Create mask")}
    </button>
  ) : null;
  const frameSourceUrl = meta?.blobUrl || meta?.thumbnailUrl;
  const frameButton = field.image_frame ? (
    <button
      type="button"
      className="btn subtle small mask-editor-open"
      disabled={locked || !frameSourceUrl}
      title={
        frameSourceUrl
          ? t("Crop, rotate, flip and resize the image")
          : t("Upload an image first.")
      }
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!locked && frameSourceUrl) setFrameEditorOpen(true);
      }}
    >
      <Crop size={14} />
      {t("Frame image")}
    </button>
  ) : null;
  const expandMaskField = field.expand_mask_field;
  const expandButton = expandMaskField ? (
    <button
      type="button"
      className="btn subtle small mask-editor-open"
      disabled={locked || !frameSourceUrl}
      title={
        frameSourceUrl
          ? t("Expand the image and generate a mask for outpainting")
          : t("Upload an image first.")
      }
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!locked && frameSourceUrl) setExpandEditorOpen(true);
      }}
    >
      <Expand size={14} />
      {t("Expand image")}
    </button>
  ) : null;
  const actionRow =
    maskSourceField || field.image_frame || expandMaskField ? (
      <div className="upload-action-row">
        {maskButton}
        {frameButton}
        {expandButton}
      </div>
    ) : null;
  const maskModal =
    maskSourceField && maskEditorOpen && maskSourceUrl ? (
      <MaskEditorModal
        toolId={toolId}
        field={field}
        sourceField={maskSourceField}
        onClose={() => setMaskEditorOpen(false)}
      />
    ) : null;
  const frameModal =
    field.image_frame && frameEditorOpen && frameSourceUrl ? (
      <ImageFrameModal
        toolId={toolId}
        field={field}
        onClose={() => setFrameEditorOpen(false)}
      />
    ) : null;
  const expandModal =
    expandMaskField && expandEditorOpen && frameSourceUrl ? (
      <ImageExpandModal
        toolId={toolId}
        field={field}
        maskField={expandMaskField}
        onClose={() => setExpandEditorOpen(false)}
      />
    ) : null;

  const applyPreprocessFlags = useCallback(
    (processed: boolean) => {
      for (const flag of field.preprocess_flags || []) {
        setValue(toolId, flag, processed);
      }
    },
    [field.preprocess_flags, setValue, toolId]
  );

  const applyFile = useCallback(
    (
      result: UploadResult,
      blobUrl?: string,
      thumbnailUrl?: string,
      preprocessed = false
    ) => {
      if (
        meta?.blobUrl?.startsWith("blob:") &&
        meta.blobUrl !== blobUrl
      ) {
        URL.revokeObjectURL(meta.blobUrl);
      }
      setFile(toolId, field.name, {
        path: result.path,
        name: result.name,
        size: result.size,
        blobUrl,
        thumbnailUrl,
        analysis: result.analysis,
      });
      applyPreprocessFlags(preprocessed);
    },
    [applyPreprocessFlags, toolId, field.name, setFile, meta?.blobUrl]
  );

  const finishUpload = useCallback(
    async (
      result: UploadResult,
      blobUrl?: string,
      thumbnailUrl?: string,
      detectionSource?: Blob | File | string
    ) => {
      if (!field.remove_bg) {
        applyFile(result, blobUrl, thumbnailUrl);
        return;
      }
      setPhase(t("Checking transparency…"));
      const alreadyCutout = detectionSource
        ? await imageHasTransparency(detectionSource)
        : false;
      if (alreadyCutout) {
        applyFile(result, blobUrl, thumbnailUrl, true);
        toast(t("The image already has no background."), "info");
        return;
      }
      setPhase(t("Removing background…"));
      try {
        const { upload: processed, artifact } = await removeBackground(result);
        applyFile(processed, artifact.url, artifact.url, true);
      } catch (error) {
        applyFile(result, blobUrl, undefined, false);
        toast(
          t("Could not remove the background: {error}. Using the original image.", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      }
    },
    [applyFile, field.remove_bg, removeBackground, toast, t]
  );

  const upload = useCallback(
    async (file: File) => {
      if (locked) return;
      setUploading(true);
      setPhase(t("Sending…"));
      const blobUrl =
        IMAGE_EXT.test(file.name) ||
        file.type.startsWith("image/") ||
        MODEL_EXT.test(file.name) ||
        AUDIO_EXT.test(file.name) ||
        file.type.startsWith("audio/") ||
        isAudioFile(field, file.name)
          ? URL.createObjectURL(file)
          : undefined;
      try {
        const result = await api.upload(file, file.name, {
          toolId,
          fieldName: field.name,
        });
        await finishUpload(result, blobUrl, undefined, file);
      } catch (error) {
        if (blobUrl) URL.revokeObjectURL(blobUrl);
        toast(
          t("Failed to upload {name}: {error}", {
            name: file.name,
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      } finally {
        setUploading(false);
      }
    },
    [field, finishUpload, toast, locked, t]
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      if (locked) return;
      setDragging(false);
      const asset = readAssetPayload(event.dataTransfer);
      if (asset) {
        setUploading(true);
        setPhase(t("Sending…"));
        void assetDrop(asset, async (result, thumbnail) => {
          await finishUpload(
            result,
            asset.url,
            thumbnail,
            asset.type === "image" ? asset.url : undefined
          );
        }).finally(() => setUploading(false));
        return;
      }
      const file = event.dataTransfer.files?.[0];
      if (file) void upload(file);
    },
    [assetDrop, finishUpload, upload, locked, t]
  );

  const pasteHandlers = useClipboardPaste({
    elementRef: controlRef,
    disabled: locked || uploading,
    onFile: (file) => void upload(file),
  });

  if (meta) {
    return (
      <FormField
        label={label ?? field.label}
        required={field.required}
        hint={field.help}
        tooltip={field.tooltip}
        htmlFor={false}
        className={`upload-field${compact ? " compact" : ""}`}
      >
        {uploading ? (
          <div className="upload-filled">
            <span className="upload-progress">
              <span className="spinner" /> {phase}
            </span>
          </div>
        ) : (
          <div
            ref={controlRef}
            className={`upload-filled${isAudioFile(field, meta.name) ? " audio" : ""}${locked ? " locked" : ""}`}
            {...pasteHandlers}
          >
            {preview && (meta.thumbnailUrl || meta.blobUrl) ? (
              <img
                className="upload-thumb"
                src={meta.thumbnailUrl || meta.blobUrl}
                alt={meta.name}
                draggable={false}
              />
            ) : (
              <div className="upload-thumb placeholder">
                <FileIcon size={18} />
              </div>
            )}
            <div className="upload-info">
              <div className="upload-name" title={meta.name}>
                {meta.name}
              </div>
              <div className="upload-size">{formatSize(meta.size)} · {t("uploaded")}</div>
              {isAudioFile(field, meta.name) && meta.blobUrl && (
                <audio
                  className="upload-audio"
                  controls
                  preload="metadata"
                  src={meta.blobUrl}
                  onClick={(event) => event.stopPropagation()}
                />
              )}
            </div>
            <div className="upload-actions">
              <button
                type="button"
                className="icon-btn"
                title={t("Replace file")}
                aria-label={t("Replace file")}
                disabled={locked}
                onClick={() => inputRef.current?.click()}
              >
                <RefreshCw size={14} />
              </button>
              <button
                type="button"
                className="icon-btn"
                title={t("Remove")}
                aria-label={t("Remove file")}
                disabled={locked}
                onClick={() => {
                  if (locked) return;
                  if (meta?.blobUrl?.startsWith("blob:")) URL.revokeObjectURL(meta.blobUrl);
                  setFile(toolId, field.name, null);
                  applyPreprocessFlags(false);
                }}
              >
                <Trash2 size={14} />
              </button>
            </div>
          </div>
        )}
        <HiddenInput
          inputRef={inputRef}
          accept={field.accept}
          disabled={locked}
          onSelect={(file) => void upload(file)}
        />
        {actionRow}
        {maskModal}
        {frameModal}
        {expandModal}
      </FormField>
    );
  }

  return (
    <FormField
      label={label ?? field.label}
      required={field.required}
      hint={field.help}
      tooltip={field.tooltip}
      htmlFor={false}
      className={`upload-field${compact ? " compact" : ""}`}
    >
      <div
        ref={controlRef}
        className={`upload-area${compact ? " compact" : ""}${dragging ? " dragover" : ""}${locked ? " locked" : ""}`}
        {...pasteHandlers}
        onClick={() => {
          if (!locked) inputRef.current?.click();
        }}
        onDragOver={(event) => {
          event.preventDefault();
          if (!locked) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        role="button"
        tabIndex={locked ? -1 : 0}
        aria-disabled={locked}
        onKeyDown={(event) => {
          if (locked) return;
          if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
        }}
      >
        {uploading ? (
          <span className="upload-progress">
            <span className="spinner" /> {phase}
          </span>
        ) : (
          <>
            <CloudUpload size={compact ? 18 : 20} />
            <span className="upload-copy">
              <span className="upload-title">{t("Upload file")}</span>
              <span className="upload-sub">
                {field.accept
                  ? t("Formats: {accept} · paste with Ctrl/Cmd+V", {
                      accept: field.accept,
                    })
                  : t("Drag, click or paste with Ctrl/Cmd+V")}
              </span>
            </span>
          </>
        )}
      </div>
      <HiddenInput
        inputRef={inputRef}
        accept={field.accept}
        disabled={locked}
        onSelect={(file) => void upload(file)}
      />
      {actionRow}
      {maskModal}
      {frameModal}
      {expandModal}
    </FormField>
  );
}
