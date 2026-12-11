import { useCallback, useRef, useState } from "react";
import { api, formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import { IconUploadCloud, IconFile, IconTrash, IconRefresh } from "./icons";
import type { ToolField } from "../types";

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

/** Drag-and-drop upload zone wired to POST /api/upload. */
export function UploadArea({ toolId, field, compact, label, preview }: UploadAreaProps) {
  const { getFile, setFile, toast } = useWorkspace();
  const meta = getFile(toolId, field.name);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);

  const upload = useCallback(
    async (file: File) => {
      setUploading(true);
      const blobUrl = IMAGE_EXT.test(file.name) || file.type.startsWith("image/")
        ? URL.createObjectURL(file)
        : undefined;
      try {
        const result = await api.upload(file, file.name);
        setFile(toolId, field.name, {
          path: result.path,
          name: result.name,
          size: result.size,
          blobUrl,
        });
      } catch (error) {
        if (blobUrl) URL.revokeObjectURL(blobUrl);
        toast(
          `Falha no upload de ${file.name}: ${error instanceof Error ? error.message : error}`,
          "error"
        );
      } finally {
        setUploading(false);
      }
    },
    [toolId, field.name, setFile, toast]
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      setDragging(false);
      const file = event.dataTransfer.files?.[0];
      if (file) void upload(file);
    },
    [upload]
  );

  if (meta) {
    return (
      <div className="field">
        {label !== undefined || field.label ? (
          <label>
            {label ?? field.label}
            {field.required && <span className="req">*</span>}
          </label>
        ) : null}
        <div className="upload-filled">
          {preview && meta.blobUrl ? (
            <img className="upload-thumb" src={meta.blobUrl} alt={meta.name} />
          ) : preview ? (
            <div className="upload-thumb placeholder">
              <IconFile size={22} />
            </div>
          ) : null}
          <div className="upload-info">
            <div className="upload-name" title={meta.name}>
              {meta.name}
            </div>
            <div className="upload-size">{formatSize(meta.size)} · enviado</div>
          </div>
          <div className="upload-actions">
            <button
              type="button"
              className="icon-btn"
              title="Trocar arquivo"
              onClick={() => inputRef.current?.click()}
            >
              <IconRefresh size={15} />
            </button>
            <button
              type="button"
              className="icon-btn"
              title="Remover"
              onClick={() => setFile(toolId, field.name, null)}
            >
              <IconTrash size={15} />
            </button>
          </div>
        </div>
        {field.help && <p className="hint">{field.help}</p>}
        <HiddenInput />
      </div>
    );
  }

  return (
    <div className="field">
      {compact ? null : (
        <label>
          {label ?? field.label}
          {field.required && <span className="req">*</span>}
        </label>
      )}
      <div
        className={`upload-area${compact ? " compact" : ""}${dragging ? " dragover" : ""}`}
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
        }}
      >
        {uploading ? (
          <span className="upload-progress">
            <span className="spinner" /> Enviando…
          </span>
        ) : (
          <>
            <IconUploadCloud size={compact ? 20 : 26} />
            <span className="upload-title">{meta ? "Trocar arquivo" : (label ?? field.label)}</span>
            <span className="upload-sub">
              {field.accept ? `Formatos: ${field.accept}` : "Arraste um arquivo ou clique para escolher"}
            </span>
          </>
        )}
      </div>
      {field.help && <p className="hint">{field.help}</p>}
      <HiddenInput />
    </div>
  );

  function HiddenInput() {
    return (
      <input
        ref={inputRef}
        type="file"
        accept={field.accept}
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void upload(file);
          event.target.value = "";
        }}
      />
    );
  }
}
