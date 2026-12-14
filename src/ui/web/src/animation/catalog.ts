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
  loopOnly?: boolean;
  rootOnly?: boolean;
}

export interface CatalogGroup {
  id: string;
  label: string;
  clips: CatalogClip[];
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
            `Catálogo não disponível (${response.status}). Instale em Configurações → Ferramentas (ou rode build/vendor-mesh2motion-animations.py no checkout).`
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
    if (filter.loopOnly && !clip.loop) return false;
    if (filter.rootOnly && !clip.rootMotion) return false;
    if (terms.length === 0) return true;
    const haystack = normalize(
      [clip.name, clip.id, clip.tags.join(" "), rigLabels.get(clip.rig) || clip.rig].join(" ")
    );
    return terms.every((term) => haystack.includes(term));
  });
}

/** Agrupa por rig, com Humano primeiro e o restante por rótulo. */
export function groupClipsByRig(clips: CatalogClip[], rigs: CatalogRig[]): CatalogGroup[] {
  const labels = new Map(rigs.map((rig) => [rig.id, rig.label]));
  const order = [...rigs].sort((a, b) => {
    if (a.id === "human") return -1;
    if (b.id === "human") return 1;
    return a.label.localeCompare(b.label, "pt");
  });
  const byRig = new Map<string, CatalogClip[]>();
  for (const clip of clips) {
    const list = byRig.get(clip.rig);
    if (list) list.push(clip);
    else byRig.set(clip.rig, [clip]);
  }
  const groups: CatalogGroup[] = [];
  for (const rig of order) {
    const list = byRig.get(rig.id);
    if (list && list.length > 0) {
      groups.push({ id: rig.id, label: rig.label, clips: list });
      byRig.delete(rig.id);
    }
  }
  for (const [id, list] of byRig) {
    if (list.length > 0) {
      groups.push({ id, label: labels.get(id) || id, clips: list });
    }
  }
  return groups;
}

export function durationLabel(clip: CatalogClip): string {
  if (!clip.duration || clip.duration <= 0) return "—";
  if (clip.duration < 1) return `${clip.duration.toFixed(2)}s`;
  return `${clip.duration.toFixed(1)}s`;
}
