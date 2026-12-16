import type { Artifact, ToolConfig, FileMeta } from "../types";

/** Arquivo interno (relatório/metadado/intermediário/referência) fora dos assets. */
export function isInternalArtifact(artifact: Artifact): boolean {
  if (typeof artifact.internal === "boolean") return artifact.internal;
  const base = (artifact.name || "").split("/").pop()?.toLowerCase() || "";
  return (
    base.endsWith(".report.json") ||
    base === "lods.json" ||
    base.endsWith("-lods.json") ||
    base.endsWith("-input.png") ||
    base.endsWith("-preview.png") ||
    base.endsWith("-thumbnail.png")
  );
}

/** Esconde artifacts internos que não devem aparecer como assets. */
export function visibleArtifacts(job: {
  tool: string;
  artifacts: Artifact[];
}): Artifact[] {
  const artifacts = job.artifacts.filter((artifact) => !isInternalArtifact(artifact));
  if (job.tool === "model3d.background") {
    return artifacts.filter((artifact) => artifact.type === "image");
  }
  return artifacts;
}

export function jobTitle(job: {
  title?: string | null;
  label?: string | null;
  tool?: string | null;
}): string {
  return job.title || job.label || job.tool || "";
}

/** Nome amigável de um asset (gerado pela IA local, fallback: filename). */
export function assetName(artifact?: {
  title?: string | null;
  name?: string | null;
} | null): string {
  return artifact?.title || artifact?.name || "";
}

/** Nome exibido no card do job: título do job; fallback preserva o comportamento atual. */
export function assetCardTitle(
  job: { title?: string | null; label?: string | null; tool?: string | null },
  artifact?: { title?: string | null } | null
): string {
  return artifact?.title || jobTitle(job);
}

export function isMediaArtifact(artifact: Artifact): boolean {
  return artifact.type === "image" || artifact.type === "audio" || artifact.type === "model";
}

/** Seleciona o artifact pelo assetKey, caindo para o primário/primeiro. */
export function pickArtifact(
  job: { id: string; tool: string; artifacts: Artifact[] } | null | undefined,
  assetKey?: string | null
): Artifact | null {
  if (!job) return null;
  const artifacts = visibleArtifacts(job);
  if (assetKey) {
    const selected = artifacts.find((item) => `${job.id}:${item.url}` === assetKey);
    if (selected) return selected;
  }
  return artifacts.find((item) => item.primary) || artifacts[0] || null;
}

export type AssetFilter = "" | "image" | "audio" | "model" | "file";

/**
 * Artifacts que viram cards na grade de Assets. "Todos" mostra mídia
 * (imagem/áudio/modelo) e só cai para arquivos quando o job não tem mídia;
 * arquivos internos (relatórios/metadados) já foram removidos por
 * `visibleArtifacts`.
 */
export function artifactsForAssetFilter(
  job: { tool: string; artifacts: Artifact[] },
  filter: AssetFilter
): Artifact[] {
  const artifacts = visibleArtifacts(job);
  if (filter === "") {
    const media = artifacts.filter(isMediaArtifact);
    return media.length > 0 ? media : artifacts;
  }
  if (filter === "file") return artifacts.filter((artifact) => !isMediaArtifact(artifact));
  return artifacts.filter((artifact) => artifact.type === filter);
}

export function statusLabel(job: { status: string; queue_position?: number }): string {
  switch (job.status) {
    case "queued":
      return job.queue_position && job.queue_position > 1
        ? `Na fila · #${job.queue_position}`
        : "Na fila";
    case "running":
      return "Executando";
    case "done":
      return "Concluído";
    case "error":
      return "Erro";
    case "canceled":
      return "Cancelado";
    case "interrupted":
      return "Interrompido";
    default:
      return job.status;
  }
}

export interface CollectResult {
  values: Record<string, unknown>;
  missing: string[];
}

/** Builds the `values` payload from the persisted form state. */
export function collectValues(
  tool: ToolConfig,
  getValue: (field: string) => unknown,
  getFile: (field: string) => FileMeta | undefined
): CollectResult {
  const values: Record<string, unknown> = {};
  const missing: string[] = [];
  for (const field of tool.fields || []) {
    const name = field.name;
    if (field.type === "file") {
      const meta = getFile(name);
      if (meta?.path) values[name] = meta.path;
      else if (field.required) missing.push(field.label || name);
      continue;
    }
    const raw = getValue(name);
    if (field.type === "checkbox") {
      values[name] = raw === true;
      continue;
    }
    if (raw === undefined || raw === null || raw === "") {
      // campo vazio: registra obrigatório faltante (não pular o check!)
      if (field.required) missing.push(field.label || name);
      continue;
    }
    if (field.type === "number" || field.type === "integer") {
      const num = Number(raw);
      if (!Number.isNaN(num)) values[name] = num;
      else if (field.required) missing.push(field.label || name);
    } else {
      values[name] = raw;
    }
    if (field.required && (raw === undefined || raw === null || String(raw).trim() === "")) {
      missing.push(field.label || name);
    }
  }
  return { values, missing };
}

export function categoryAccent(categoryId: string): string {
  switch (categoryId) {
    case "audio":
      return "var(--cat-audio)";
    case "image":
      return "var(--cat-image)";
    case "model3d":
      return "var(--cat-model3d)";
    case "rig":
      return "var(--cat-rig)";
    default:
      return "var(--accent)";
  }
}
