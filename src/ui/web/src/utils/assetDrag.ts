import type { Artifact, JobSummary, ToolField } from "../types";

/** Custom payload for an asset dragged from the Assets panel or canvas gallery. */
export const ASSET_DRAG_TYPE = "application/x-aigametools-asset";

export interface AssetDragPayload {
  url: string;
  name: string;
  type: string;
  jobId?: string;
  variation?: number | string | null;
  capabilities?: string[];
  thumbnail?: string;
}

export function jobIdFromArtifactUrl(url: string): string | null {
  const match = /\/api\/jobs\/([^/]+)\/files\//.exec(url || "");
  return match ? decodeURIComponent(match[1]) : null;
}

export function assetDragPayload(
  job: Pick<JobSummary, "id" | "thumbnail_url">,
  artifact: Artifact
): string {
  const payload: AssetDragPayload = {
    url: artifact.url,
    name: artifact.name,
    type: artifact.type,
    jobId: job.id,
    variation: artifact.variation ?? null,
    capabilities: artifact.capabilities,
    thumbnail:
      artifact.type === "image" ? artifact.url : job.thumbnail_url || undefined,
  };
  return JSON.stringify(payload);
}

export function readAssetPayload(
  dataTransfer: React.DragEvent["dataTransfer"]
): AssetDragPayload | null {
  const raw = dataTransfer.getData(ASSET_DRAG_TYPE) || dataTransfer.getData("text/plain");
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<AssetDragPayload>;
    if (parsed.url && parsed.name && parsed.type) {
      return {
        url: parsed.url,
        name: parsed.name,
        type: parsed.type,
        jobId:
          typeof parsed.jobId === "string"
            ? parsed.jobId
            : jobIdFromArtifactUrl(parsed.url) || undefined,
        variation:
          typeof parsed.variation === "number" || typeof parsed.variation === "string"
            ? parsed.variation
            : undefined,
        capabilities: Array.isArray(parsed.capabilities)
          ? parsed.capabilities.filter((item): item is string => typeof item === "string")
          : undefined,
        thumbnail: typeof parsed.thumbnail === "string" ? parsed.thumbnail : undefined,
      };
    }
  } catch {
    /* not a dragged asset */
  }
  return null;
}

const IMAGE_ACCEPT_EXTS = [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".avif", ".tif", ".tiff"];
const AUDIO_ACCEPT_EXTS = [".wav", ".wav32", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a"];
const MODEL_ACCEPT_EXTS = [".glb", ".gltf", ".obj", ".ply", ".fbx"];

/** Capabilities a field requires, inferred from `accept` when not explicit. */
export function requiredCapabilities(field: ToolField): string[] {
  if (Array.isArray(field.requires_capabilities) && field.requires_capabilities.length > 0) {
    return field.requires_capabilities;
  }
  const accept = String(field.accept || "").toLowerCase();
  const tokens = accept
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  const exts = tokens.filter((item) => item.startsWith("."));
  const required: string[] = [];
  if (
    accept.includes("image/") ||
    exts.some((ext) => IMAGE_ACCEPT_EXTS.includes(ext))
  ) {
    required.push("image");
  }
  if (
    accept.includes("audio/") ||
    exts.some((ext) => AUDIO_ACCEPT_EXTS.includes(ext))
  ) {
    required.push("audio");
  }
  if (
    accept.includes("model/") ||
    exts.some((ext) => MODEL_ACCEPT_EXTS.includes(ext))
  ) {
    required.push("model");
  }
  if (accept.includes("application/json") || accept.includes("text/json") || (exts.length > 0 && exts.every((ext) => ext === ".json"))) {
    required.push("json");
  }
  return required;
}

export function artifactSupportsField(
  artifact: Pick<Artifact, "capabilities"> | null | undefined,
  field: ToolField | null | undefined
): boolean {
  if (!artifact || !field) return false;
  const required = requiredCapabilities(field);
  if (required.length === 0) return true;
  if (!Array.isArray(artifact.capabilities)) return true;
  const have = new Set(artifact.capabilities);
  return required.every((capability) => have.has(capability));
}
