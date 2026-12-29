const MIME_EXTENSIONS: Record<string, string> = {
  "image/png": "png",
  "image/jpeg": "jpg",
  "image/jpg": "jpg",
  "image/gif": "gif",
  "image/webp": "webp",
  "image/bmp": "bmp",
  "image/avif": "avif",
  "image/tiff": "tif",
  "image/svg+xml": "svg",
  "audio/wav": "wav",
  "audio/x-wav": "wav",
  "audio/mpeg": "mp3",
  "audio/flac": "flac",
  "audio/ogg": "ogg",
  "audio/opus": "opus",
  "audio/aac": "aac",
  "audio/mp4": "m4a",
  "application/json": "json",
};

function extensionForMime(type: string): string {
  const mime = type.toLowerCase().split(";")[0].trim();
  if (!mime) return "";
  if (MIME_EXTENSIONS[mime]) return MIME_EXTENSIONS[mime];
  const [kind, subtype] = mime.split("/");
  if (!subtype || !["image", "audio", "video"].includes(kind)) return "";
  const cleaned = subtype
    .replace(/^x-/, "")
    .split("+")[0]
    .replace(/[^a-z0-9]/g, "");
  return cleaned === "jpeg" ? "jpg" : cleaned;
}

function hasExtension(name: string): boolean {
  return /\.[a-z0-9]{1,10}$/i.test(name.trim());
}

function normalizeClipboardFile(file: File): File {
  const mime = file.type.split(";")[0].trim().toLowerCase();
  const original = file.name.trim();
  if (original && hasExtension(original)) return file;
  const extension = extensionForMime(mime);
  const base = original || (mime.startsWith("image/") ? "pasted-image" : "pasted-file");
  return new File([file], extension ? `${base}.${extension}` : base, {
    type: file.type,
    lastModified: file.lastModified,
  });
}

export function readClipboardFile(data: DataTransfer | null): File | null {
  if (!data) return null;
  for (const item of Array.from(data.items ?? [])) {
    if (item.kind !== "file") continue;
    const file = item.getAsFile();
    if (file) return normalizeClipboardFile(file);
  }
  const file = data.files?.[0];
  return file ? normalizeClipboardFile(file) : null;
}

export function clipboardHasPlainText(data: DataTransfer | null): boolean {
  const text = data?.getData("text/plain");
  return Boolean(text && text.trim());
}
