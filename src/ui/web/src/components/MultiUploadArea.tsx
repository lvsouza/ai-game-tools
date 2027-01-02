import { useCallback, useRef, useState, type MutableRefObject } from "react";
import { api, formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import { useClipboardPaste } from "../hooks/useClipboardPaste";
import { readAssetPayload, type AssetDragPayload } from "../utils/assetDrag";
import { ArrowDown, ArrowUp, CloudUpload, Trash2 } from "lucide-react";
import type { FileMeta, ToolField, UploadResult } from "../types";
import { FormField } from "./FormControls";

interface MultiUploadAreaProps {
  toolId: string;
  field: ToolField;
  /** First image number shown in badges/prompt insertion (1-based). */
  startIndex?: number;
  /** Optional prompt field to receive "image N" insertions. */
  promptField?: string;
  label?: string;
}

interface MultiHiddenInputProps {
  inputRef: MutableRefObject<HTMLInputElement | null>;
  accept?: string;
  disabled?: boolean;
  onSelect: (files: File[]) => void;
}

function MultiHiddenInput({
  inputRef,
  accept,
  disabled,
  onSelect,
}: MultiHiddenInputProps) {
  return (
    <input
      ref={inputRef}
      type="file"
      accept={accept}
      multiple
      hidden
      disabled={disabled}
      onChange={(event) => {
        const files = Array.from(event.target.files || []);
        if (files.length > 0 && !disabled) onSelect(files);
        event.target.value = "";
      }}
    />
  );
}

export function MultiUploadArea({
  toolId,
  field,
  startIndex = 2,
  promptField,
  label,
}: MultiUploadAreaProps) {
  const {
    getFiles,
    setFiles,
    getValue,
    setValue,
    toast,
    formRestoring,
    t,
  } = useWorkspace();
  const locked = formRestoring;
  const files = getFiles(toolId, field.name);
  const maxFiles = field.max_files ?? 4;
  const inputRef = useRef<HTMLInputElement | null>(null);
  const controlRef = useRef<HTMLDivElement | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);

  const removeFileAt = useCallback(
    (index: number) => {
      const current = getFiles(toolId, field.name);
      const target = current[index];
      if (target?.blobUrl?.startsWith("blob:")) {
        URL.revokeObjectURL(target.blobUrl);
      }
      setFiles(
        toolId,
        field.name,
        current.filter((_, position) => position !== index)
      );
    },
    [field.name, getFiles, setFiles, toolId]
  );

  const appendMetas = useCallback(
    (metas: FileMeta[]) => {
      if (metas.length === 0) return;
      const current = getFiles(toolId, field.name);
      const room = Math.max(0, maxFiles - current.length);
      const accepted = metas.slice(0, room);
      if (accepted.length < metas.length) {
        toast(
          t("Only {count} additional reference(s) allowed.", { count: maxFiles }),
          "info"
        );
      }
      for (const rejected of metas.slice(room)) {
        if (rejected.blobUrl?.startsWith("blob:")) URL.revokeObjectURL(rejected.blobUrl);
      }
      if (accepted.length > 0) {
        setFiles(toolId, field.name, [...current, ...accepted]);
      }
    },
    [field.name, getFiles, maxFiles, setFiles, toast, t, toolId]
  );

  const uploadFiles = useCallback(
    async (selected: File[]) => {
      if (locked || uploading) return;
      const current = getFiles(toolId, field.name);
      const room = Math.max(0, maxFiles - current.length);
      if (room === 0) {
        toast(
          t("Only {count} additional reference(s) allowed.", { count: maxFiles }),
          "info"
        );
        return;
      }
      const filesToUpload = selected.slice(0, room);
      if (selected.length > room) {
        toast(
          t("Only {count} additional reference(s) allowed.", { count: maxFiles }),
          "info"
        );
      }
      setUploading(true);
      const uploaded: FileMeta[] = [];
      for (const file of filesToUpload) {
        const blobUrl = URL.createObjectURL(file);
        try {
          const result = await api.upload(file, file.name, {
            toolId,
            fieldName: field.name,
          });
          uploaded.push({
            path: result.path,
            name: result.name,
            size: result.size,
            blobUrl,
            analysis: result.analysis,
          });
        } catch (error) {
          URL.revokeObjectURL(blobUrl);
          toast(
            t("Failed to upload {name}: {error}", {
              name: file.name,
              error: error instanceof Error ? error.message : String(error),
            }),
            "error"
          );
        }
      }
      appendMetas(uploaded);
      setUploading(false);
    },
    [appendMetas, field.name, getFiles, locked, maxFiles, setUploading, t, toast, toolId, uploading]
  );

  const uploadAsset = useCallback(
    async (payload: AssetDragPayload) => {
      if (locked || uploading) return;
      try {
        let result: UploadResult;
        let blobUrl = payload.url;
        let thumbnailUrl = payload.thumbnail;
        if (payload.jobId) {
          result = await api.attachAsset({
            job_id: payload.jobId,
            artifact: payload.name,
            target_tool: toolId,
            target_field: field.name,
          });
        } else {
          const response = await fetch(payload.url);
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          const blob = await response.blob();
          const file = new File([blob], payload.name, {
            type: blob.type || "application/octet-stream",
          });
          result = await api.upload(file, file.name, {
            toolId,
            fieldName: field.name,
          });
          blobUrl = URL.createObjectURL(blob);
          thumbnailUrl = undefined;
        }
        appendMetas([
          {
            path: result.path,
            name: result.name,
            size: result.size,
            blobUrl,
            thumbnailUrl,
            analysis: result.analysis,
          },
        ]);
        toast(t("{name} added as a reference.", { name: payload.name }), "ok");
      } catch (error) {
        toast(
          t("Failed to use the dragged asset: {error}", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      }
    },
    [appendMetas, field.name, locked, t, toast, toolId, uploading]
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      if (locked) return;
      setDragging(false);
      const asset = readAssetPayload(event.dataTransfer);
      if (asset) {
        void uploadAsset(asset);
        return;
      }
      const dropped = Array.from(event.dataTransfer.files || []);
      if (dropped.length > 0) void uploadFiles(dropped);
    },
    [locked, uploadAsset, uploadFiles]
  );

  const pasteHandlers = useClipboardPaste({
    elementRef: controlRef,
    disabled: locked || uploading,
    onFile: (file) => void uploadFiles([file]),
  });

  const moveFile = (index: number, direction: -1 | 1) => {
    const nextIndex = index + direction;
    const current = getFiles(toolId, field.name);
    if (nextIndex < 0 || nextIndex >= current.length) return;
    const next = [...current];
    [next[index], next[nextIndex]] = [next[nextIndex], next[index]];
    setFiles(toolId, field.name, next);
  };

  const insertInPrompt = (imageNumber: number) => {
    if (!promptField) return;
    const current = String(getValue(toolId, promptField) || "");
    const token = `image ${imageNumber}`;
    if (current.includes(token)) return;
    const next = current.trim() ? `${current.replace(/\s+$/, "")} ${token}` : token;
    setValue(toolId, promptField, next);
  };

  const hasRoom = files.length < maxFiles;

  return (
    <FormField
      label={label ?? field.label}
      tooltip={field.tooltip}
      hint={field.help}
      htmlFor={false}
      className="upload-field multi-upload-field"
    >
      <div
        ref={controlRef}
        className={`multi-upload-drop${dragging ? " dragover" : ""}${locked ? " locked" : ""}`}
        {...pasteHandlers}
        onDragOver={(event) => {
          event.preventDefault();
          if (!locked) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        {files.length > 0 && (
          <div className="multi-upload-list">
            {files.map((file, index) => {
              const imageNumber = startIndex + index;
              return (
                <div className="multi-upload-card" key={`${file.path}-${index}`}>
                  <div className="multi-upload-thumb">
                    {file.blobUrl || file.thumbnailUrl ? (
                      <img
                        src={file.thumbnailUrl || file.blobUrl}
                        alt={file.name}
                        draggable={false}
                      />
                    ) : null}
                    <span className="multi-upload-badge">
                      {t("Image {index}", { index: imageNumber })}
                    </span>
                  </div>
                  <div className="multi-upload-info">
                    <div className="multi-upload-name" title={file.name}>
                      {file.name}
                    </div>
                    <div className="multi-upload-size">{formatSize(file.size)}</div>
                    {promptField && (
                      <button
                        type="button"
                        className="multi-upload-insert"
                        onClick={() => insertInPrompt(imageNumber)}
                        title={t("Insert reference in the prompt")}
                      >
                        {t("Insert in prompt")}
                      </button>
                    )}
                  </div>
                  <div className="multi-upload-actions">
                    <button
                      type="button"
                      className="icon-btn"
                      disabled={locked || index === 0}
                      onClick={() => moveFile(index, -1)}
                      title={t("Move up")}
                      aria-label={t("Move up")}
                    >
                      <ArrowUp size={13} />
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      disabled={locked || index === files.length - 1}
                      onClick={() => moveFile(index, 1)}
                      title={t("Move down")}
                      aria-label={t("Move down")}
                    >
                      <ArrowDown size={13} />
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      disabled={locked}
                      onClick={() => removeFileAt(index)}
                      title={t("Remove")}
                      aria-label={t("Remove file")}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {hasRoom ? (
          <button
            type="button"
            className="multi-upload-add"
            disabled={locked || uploading}
            onClick={() => inputRef.current?.click()}
          >
            <CloudUpload size={17} />
            <span className="multi-upload-add-copy">
              <span className="multi-upload-add-title">
                {uploading ? t("Sending…") : t("Add references")}
              </span>
              <span className="multi-upload-add-sub">
                {t("Up to {count} images · drag, click or paste", {
                  count: maxFiles,
                })}
              </span>
            </span>
            {uploading && <span className="spinner" />}
          </button>
        ) : (
          <div className="multi-upload-limit">
            {t("Reference limit reached ({count}).", { count: maxFiles })}
          </div>
        )}
      </div>
      <MultiHiddenInput
        inputRef={inputRef}
        accept={field.accept}
        disabled={locked || uploading}
        onSelect={(selected) => void uploadFiles(selected)}
      />
    </FormField>
  );
}
