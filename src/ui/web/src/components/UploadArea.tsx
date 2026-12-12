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

/** Payload customizado de um asset arrastado do painel de Assets. */
export const ASSET_DRAG_TYPE = "application/x-aigametools-asset";

interface AssetDragPayload {
  url: string;
  name: string;
  type: string;
  thumbnail?: string;
}

function readAssetPayload(dataTransfer: React.DragEvent["dataTransfer"]): AssetDragPayload | null {
  const raw = dataTransfer.getData(ASSET_DRAG_TYPE) || dataTransfer.getData("text/plain");
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<AssetDragPayload>;
    if (parsed.url && parsed.name && parsed.type) {
      return {
        url: parsed.url,
        name: parsed.name,
        type: parsed.type,
        thumbnail: typeof parsed.thumbnail === "string" ? parsed.thumbnail : undefined,
      };
    }
  } catch {
    /* não é um asset arrastado */
  }
  return null;
}

/** Drag & drop de um asset do painel de Assets: baixa e envia via /api/upload. */
function useAssetDrop() {
  const { toast } = useWorkspace();
  return async (
    payload: AssetDragPayload,
    apply: (meta: { path: string; name: string; size: number }, thumbnail?: string) => void
  ) => {
    try {
      const response = await fetch(payload.url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();
      const file = new File([blob], payload.name, { type: blob.type || "application/octet-stream" });
      const result = await api.upload(file, file.name);
      apply(result, payload.thumbnail);
      toast(`${payload.name} aplicado do painel de assets.`, "ok");
    } catch (error) {
      toast(
        `Falha ao usar o asset arrastado: ${error instanceof Error ? error.message : error}`,
        "error"
      );
    }
  };
}

/** Drag-and-drop upload zone wired to POST /api/upload; aceita também assets arrastados do painel de Assets. */
export function UploadArea({ toolId, field, compact, label, preview }: UploadAreaProps) {
  const { getFile, setFile, toast } = useWorkspace();
  const meta = getFile(toolId, field.name);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const assetDrop = useAssetDrop();

  const applyFile = useCallback(
    (
      result: { path: string; name: string; size: number },
      blobUrl?: string,
      thumbnailUrl?: string
    ) => {
      setFile(toolId, field.name, {
        path: result.path,
        name: result.name,
        size: result.size,
        blobUrl,
        thumbnailUrl,
      });
    },
    [toolId, field.name, setFile]
  );

  const upload = useCallback(
    async (file: File) => {
      setUploading(true);
      const blobUrl = IMAGE_EXT.test(file.name) || file.type.startsWith("image/")
        ? URL.createObjectURL(file)
        : undefined;
      try {
        const result = await api.upload(file, file.name);
        applyFile(result, blobUrl);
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
    [applyFile, toast]
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      setDragging(false);
      const asset = readAssetPayload(event.dataTransfer);
      if (asset) {
        setUploading(true);
        void assetDrop(asset, (result, thumbnail) =>
          applyFile(
            result,
            asset.type === "image" ? asset.url : undefined,
            thumbnail
          )
        ).finally(() => setUploading(false));
        return;
      }
      const file = event.dataTransfer.files?.[0];
      if (file) void upload(file);
    },
    [assetDrop, applyFile, upload]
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
          {preview && (meta.thumbnailUrl || meta.blobUrl) ? (
            <img
              className="upload-thumb"
              src={meta.thumbnailUrl || meta.blobUrl}
              alt={meta.name}
              draggable={false}
            />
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
