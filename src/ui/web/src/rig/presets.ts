import { readStoredLocale, translate } from "../i18n";

const t = (key: string, params?: Record<string, string | number>) =>
  translate(readStoredLocale() ?? "en", key, params);

export type HandVariant = "all-fingers" | "thumb-and-index" | "simplified-hand" | "single-bone";

export interface RigPreset {
  id: string;
  label: string;
  kind: string;
  position_bone: string;
  skeleton: string;
  reference: string;
  hand_variants: HandVariant[];
}

interface RigPresetCatalog {
  version: number;
  source: string;
  commit: string;
  license: string;
  rigs: RigPreset[];
}

let cached: RigPresetCatalog | null = null;
let pending: Promise<RigPresetCatalog> | null = null;

export async function loadRigPresets(): Promise<RigPreset[]> {
  if (cached) return cached.rigs;
  if (!pending) {
    pending = fetch("/rig-presets/catalog.json")
      .then(async (response) => {
        if (!response.ok) throw new Error(t("Rig presets unavailable ({status})", { status: response.status }));
        const data = (await response.json()) as RigPresetCatalog;
        cached = data;
        return data;
      })
      .catch((error) => {
        pending = null;
        throw error;
      });
  }
  const data = await pending;
  return data.rigs;
}

export function handVariantLabel(variant: HandVariant): string {
  switch (variant) {
    case "all-fingers":
      return "All fingers";
    case "thumb-and-index":
      return "Thumb + index";
    case "simplified-hand":
      return "Simplified hand";
    case "single-bone":
      return "Single bone";
  }
}

/** Adapts the human skeleton to the chosen hand variant (ported from Mesh2Motion). */
export function applyHandVariant(bones: { name: string; remove: () => void }[], variant: HandVariant): void {
  if (variant === "all-fingers") return;
  const isFinger = (name: string) =>
    /(thumb|index|middle|ring|pinky|finger)/i.test(name);
  const isTip = (name: string) => /(leaf|tip|end)/i.test(name);
  for (const bone of bones) {
    const name = bone.name.toLowerCase();
    if (!/hand|finger|thumb|index|middle|ring|pinky/.test(name)) continue;
    if (variant === "simplified-hand") {
      if (isTip(name) || /_0[234]_leaf/.test(name)) bone.remove();
    } else if (variant === "thumb-and-index") {
      if (isFinger(name) && !name.includes("thumb") && !name.includes("index")) bone.remove();
    } else if (variant === "single-bone") {
      if (isFinger(name) && !name.includes("middle")) bone.remove();
      else if (isTip(name)) bone.remove();
    }
  }
}
