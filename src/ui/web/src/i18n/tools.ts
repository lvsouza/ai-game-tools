import type { ToolsConfig } from "../types";
import type { Locale } from "./index";

export interface ToolsLocalizationOverlay {
  categories?: Record<string, { label?: string }>;
  types?: Record<string, { label?: string }>;
  tools?: Record<
    string,
    {
      label?: string;
      description?: string;
      tagline?: string;
      fieldLabels?: Record<string, string>;
    }
  >;
}

export function applyToolsOverlay(
  config: ToolsConfig,
  overlay: ToolsLocalizationOverlay | null,
  locale: Locale
): ToolsConfig {
  if (!overlay || locale !== "pt-BR") return config;
  const next = structuredClone(config);
  for (const category of next.categories || []) {
    const label = overlay.categories?.[category.id]?.label;
    if (label) category.label = label;
  }
  for (const type of next.types || []) {
    const label = overlay.types?.[type.id]?.label;
    if (label) type.label = label;
  }
  for (const [toolId, tool] of Object.entries(next.tools || {})) {
    const entry = overlay.tools?.[toolId];
    if (!entry) continue;
    if (entry.label) tool.label = entry.label;
    if (entry.description) tool.description = entry.description;
    if (entry.tagline && tool.ui) tool.ui.tagline = entry.tagline;
    if (entry.fieldLabels) {
      (tool.fields || []).forEach((field, index) => {
        const label = entry.fieldLabels?.[String(index)];
        if (label) field.label = label;
      });
    }
  }
  return next;
}
