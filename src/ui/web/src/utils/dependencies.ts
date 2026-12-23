import type { DependencyPart, DependencyTool, ToolConfig, ToolsConfig } from "../types";

export const PART_ORDER = ["runtime", "models"] as const;
export type PartKey = (typeof PART_ORDER)[number];

export function isInstalled(part: DependencyPart | undefined): boolean {
  return Boolean(part && (part.status === "installed" || part.status === "embedded"));
}

export interface RequirementSource {
  id: string;
  label: string;
  description?: string;
  icon?: string;
  category: string;
  dependencies: DependencyTool[];
  utility?: boolean;
}

/** Invert ui_tools: every UI tool with its direct + transitive dependencies. */
export function buildRequirementSources(
  config: ToolsConfig | null,
  dependencies: DependencyTool[],
  t: (key: string) => string
): RequirementSource[] {
  if (!config) return [];
  const byId = new Map(dependencies.map((dep) => [dep.id, dep]));
  const expand = (direct: DependencyTool[]): DependencyTool[] => {
    const result: DependencyTool[] = [];
    const seen = new Set<string>();
    const visit = (dep: DependencyTool) => {
      for (const required of dep.requires || []) {
        const child = byId.get(required);
        if (child) visit(child);
      }
      if (seen.has(dep.id)) return;
      seen.add(dep.id);
      result.push(dep);
    };
    direct.forEach(visit);
    return result;
  };
  const sources: RequirementSource[] = [];
  for (const tool of Object.values(config.tools || {}) as ToolConfig[]) {
    const direct = dependencies.filter((dep) => (dep.ui_tools || []).includes(tool.id));
    if (!direct.length) continue;
    sources.push({
      id: tool.id,
      label: tool.label,
      description: tool.description,
      icon: tool.ui?.icon,
      category: tool.category,
      dependencies: expand(direct),
    });
  }
  const localai = byId.get("localai");
  if (localai) {
    sources.push({
      id: "prompts",
      label: t("Prompt improvement and translation"),
      description: t(
        "Local AI runtime and the shared Qwen3-4B used to translate/improve prompts and to name jobs and assets."
      ),
      icon: "texture",
      category: "utility",
      dependencies: expand([localai]),
      utility: true,
    });
  }
  return sources;
}

/** How many tool sources use each dependency (to flag shared packages). */
export function sharedUsageFor(sources: RequirementSource[]): Map<string, number> {
  const usage = new Map<string, number>();
  for (const source of sources) {
    for (const dep of source.dependencies) {
      usage.set(dep.id, (usage.get(dep.id) || 0) + 1);
    }
  }
  return usage;
}

/** Required runtime/models parts that are not installed yet. */
export function missingParts(dep: DependencyTool): PartKey[] {
  return PART_ORDER.filter((key) => {
    const part = dep.parts[key];
    return Boolean(part?.required) && !isInstalled(part);
  });
}

export function sourceInstalled(source: RequirementSource): boolean {
  return source.dependencies.every((dep) => missingParts(dep).length === 0);
}

/** Total bytes still to download for a tool source. */
export function sourceMissingSize(source: RequirementSource): number {
  return source.dependencies.reduce(
    (total, dep) =>
      total +
      missingParts(dep).reduce((sum, key) => sum + (dep.parts[key]?.size || 0), 0),
    0
  );
}
