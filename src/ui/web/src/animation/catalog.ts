/** Metadados do catálogo de animações vendorizadas do Mesh2Motion (CC0). */

export interface CatalogRig {
  id: string;
  label: string;
  fps: number;
  count: number;
}

export interface CatalogClip {
  id: string;
  name: string;
  rig: string;
  file: string;
  url: string;
  thumbnail: string;
  tags: string[];
  loop: boolean;
  rootMotion: boolean;
  duration: number;
  frameCount: number;
  size: number;
}

export interface Catalog {
  version: number;
  source: string;
  commit: string;
  license: string;
  generated: string;
  rigs: CatalogRig[];
  clips: CatalogClip[];
}

export interface CatalogFilter {
  query?: string;
  rig?: string;
  tag?: string;
  loopOnly?: boolean;
  rootOnly?: boolean;
}

let cache: Catalog | null = null;
let pending: Promise<Catalog> | null = null;

export async function loadCatalog(): Promise<Catalog> {
  if (cache) return cache;
  if (!pending) {
    pending = fetch("/animation-catalog/catalog.json")
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(
            `Catálogo não disponível (${response.status}). Rode build/vendor-mesh2motion-animations.py.`
          );
        }
        const data = (await response.json()) as Catalog;
        cache = data;
        return data;
      })
      .catch((error) => {
        pending = null;
        throw error;
      });
  }
  return pending;
}

/** Minúsculas, sem acentos e com `_`/`-` como espaços. */
export function normalize(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[_-]+/g, " ")
    .trim();
}

/** "Attack_Ground_Pound" -> "Attack Ground Pound". */
export function prettyName(name: string): string {
  return name
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase())
    .trim();
}

export function filterClips(
  clips: CatalogClip[],
  rigs: CatalogRig[],
  filter: CatalogFilter
): CatalogClip[] {
  const query = normalize(filter.query || "");
  const terms = query.split(/\s+/).filter(Boolean);
  const rigLabels = new Map(rigs.map((rig) => [rig.id, normalize(rig.label)]));
  return clips.filter((clip) => {
    if (filter.rig && filter.rig !== "all" && clip.rig !== filter.rig) return false;
    if (filter.tag && filter.tag !== "all" && !clip.tags.includes(filter.tag)) return false;
    if (filter.loopOnly && !clip.loop) return false;
    if (filter.rootOnly && !clip.rootMotion) return false;
    if (terms.length === 0) return true;
    const haystack = normalize(
      [clip.name, clip.id, clip.tags.join(" "), rigLabels.get(clip.rig) || clip.rig].join(" ")
    );
    return terms.every((term) => haystack.includes(term));
  });
}

export function catalogTags(clips: CatalogClip[]): { tag: string; count: number }[] {
  const counts = new Map<string, number>();
  for (const clip of clips) {
    for (const tag of clip.tags) {
      counts.set(tag, (counts.get(tag) || 0) + 1);
    }
  }
  return Array.from(counts.entries())
    .map(([tag, count]) => ({ tag, count }))
    .sort((a, b) => b.count - a.count || a.tag.localeCompare(b.tag));
}

export function durationLabel(clip: CatalogClip): string {
  if (!clip.duration || clip.duration <= 0) return "—";
  if (clip.duration < 1) return `${clip.duration.toFixed(2)}s`;
  return `${clip.duration.toFixed(1)}s`;
}
