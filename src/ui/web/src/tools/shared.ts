import type { Artifact, ToolConfig, FileMeta } from "../types";

/** Esconde artifacts internos que não devem aparecer como assets. */
export function visibleArtifacts(job: {
  tool: string;
  artifacts: Artifact[];
}): Artifact[] {
  if (job.tool === "model3d.background") {
    return job.artifacts.filter((artifact) => artifact.type === "image");
  }
  return job.artifacts;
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
