import { api } from "../api/client";
import type { FileMeta } from "../types";

export function jobInputUrl(
  jobId: string,
  fieldName: string,
  index?: number
): string {
  const base = `/api/jobs/${encodeURIComponent(jobId)}/inputs/${encodeURIComponent(fieldName)}`;
  return typeof index === "number" ? `${base}?index=${index}` : base;
}

/** Restores a file field (single path or list of paths) from a job. */
export async function restoreJobFileField(
  jobId: string,
  fieldName: string,
  raw: unknown
): Promise<FileMeta[]> {
  const isList = Array.isArray(raw);
  const items = isList
    ? raw.filter((item): item is string => typeof item === "string" && item.trim() !== "")
    : typeof raw === "string" && raw.trim() !== ""
      ? [raw]
      : [];
  const files: FileMeta[] = [];
  for (let index = 0; index < items.length; index += 1) {
    const attached = await api.attachAsset({
      job_id: jobId,
      field: fieldName,
      ...(isList ? { index } : {}),
    });
    const rawName = attached.name || fieldName;
    const filename = rawName.replace(/^[0-9a-f]{32}-/i, "") || rawName;
    files.push({
      path: attached.path,
      name: filename,
      size: attached.size,
      blobUrl: jobInputUrl(jobId, fieldName, isList ? index : undefined),
      analysis: attached.analysis,
    });
  }
  return files;
}
