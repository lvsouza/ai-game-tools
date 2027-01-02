import type { Artifact, FileMeta, JobSnapshot, JobSummary, ToolField, ToolsConfig } from "../../types";
import { assetName, pickArtifact } from "../../tools/shared";
import { readStoredLocale, translate } from "../../i18n";
import type { LoadingInputs } from "./LoadingStage";

const t = (key: string, params?: Record<string, string | number>) =>
  translate(readStoredLocale() ?? "en", key, params);

export function jobInputUrl(jobId: string, fieldName: string): string {
  return `/api/jobs/${encodeURIComponent(jobId)}/inputs/${encodeURIComponent(fieldName)}`;
}

function firstPath(value: unknown): string | null {
  if (typeof value === "string" && value.trim()) return value;
  if (Array.isArray(value)) {
    const first = value.find((item) => typeof item === "string" && item.trim());
    return typeof first === "string" ? first : null;
  }
  return null;
}

function fileFieldValue(job: JobSnapshot, fields: ToolField[], names: string[]): {
  field: ToolField;
  value: string;
} | null {
  for (const name of names) {
    const field = fields.find((item) => item.name === name && item.type === "file");
    const value = firstPath(job.values?.[name]);
    if (field && value) return { field, value };
  }
  return null;
}

function localOrInputUrl(
  job: JobSnapshot,
  field: ToolField,
  getFile: (toolId: string, fieldName: string) => FileMeta | undefined
): string | undefined {
  const local = getFile(job.tool, field.name);
  const jobValue = firstPath(job.values?.[field.name]);
  if (local?.blobUrl && jobValue && local.path === jobValue) {
    return local.blobUrl;
  }
  return jobInputUrl(job.id, field.name);
}

function sourceJobOf(job: JobSnapshot, jobs: JobSummary[]): JobSummary | null {
  const raw = job.values?.source_job;
  if (typeof raw !== "string" || !raw) return null;
  return jobs.find((item) => item.id === raw) || null;
}

export function buildLoadingInputs(
  job: JobSnapshot,
  config: ToolsConfig | null,
  jobs: JobSummary[],
  getFile: (toolId: string, fieldName: string) => FileMeta | undefined
): LoadingInputs {
  const fields = config?.tools?.[job.tool]?.fields || [];
  const image = fileFieldValue(job, fields, ["ref_image", "image"]);
  const model = fileFieldValue(job, fields, ["mesh", "input", "target"]);
  const inputs: LoadingInputs = {};
  if (image) inputs.imageUrl = localOrInputUrl(job, image.field, getFile);
  if (model) inputs.modelUrl = localOrInputUrl(job, model.field, getFile);

  if (
    job.tool === "model3d.texture" &&
    !inputs.modelUrl &&
    !inputs.imageUrl
  ) {
    const source = sourceJobOf(job, jobs);
    const sourceArtifact = source ? pickArtifact(source, null) : null;
    if (sourceArtifact?.type === "model") inputs.modelUrl = sourceArtifact.url;
    else if (source?.thumbnail_url) inputs.imageUrl = source.thumbnail_url;
  }
  if (job.tool === "model3d.shape" && !inputs.imageUrl) {
    const local = getFile("model3d.shape", "image");
    if (local?.blobUrl) inputs.imageUrl = local.blobUrl;
  }
  return inputs;
}

export interface CompareCandidate {
  url: string;
  name: string;
}

export function getCompareCandidate(
  job: JobSnapshot,
  artifact: Artifact | null,
  config: ToolsConfig | null,
  jobs: JobSummary[],
  getFile: (toolId: string, fieldName: string) => FileMeta | undefined
): CompareCandidate | null {
  if (!artifact) return null;
  const fields = config?.tools?.[job.tool]?.fields || [];

  if (artifact.type === "model") {
    const input = fileFieldValue(job, fields, ["mesh", "input", "target"]);
    if (input) {
      return {
        url: localOrInputUrl(job, input.field, getFile) || jobInputUrl(job.id, input.field.name),
        name: input.field.label || input.field.name,
      };
    }
    const source = sourceJobOf(job, jobs);
    const sourceArtifact = source ? pickArtifact(source, null) : null;
    if (sourceArtifact?.type === "model") {
      return { url: sourceArtifact.url, name: assetName(sourceArtifact) || t("Source") };
    }
  }

  if (artifact.type === "image") {
    const input = fileFieldValue(job, fields, ["ref_image", "image"]);
    if (input && job.tool !== "model3d.texture") {
      return {
        url: localOrInputUrl(job, input.field, getFile) || jobInputUrl(job.id, input.field.name),
        name: input.field.label || t("Original"),
      };
    }
    if (job.tool === "model3d.texture") {
      const source = sourceJobOf(job, jobs);
      const sourceArtifact = source ? pickArtifact(source, null) : null;
      if (sourceArtifact?.type === "image") {
        return { url: sourceArtifact.url, name: assetName(sourceArtifact) || t("Original texture") };
      }
      if (source?.thumbnail_url) {
        return { url: source.thumbnail_url, name: t("Original texture") };
      }
    }
  }
  return null;
}
