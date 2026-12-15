import type { BufferGeometry } from "three";

const cache = new WeakMap<BufferGeometry, number[][]>();

/** Connected vertex indices per vertex (adapted from Mesh2Motion, MIT). */
export function vertexAdjacency(geometry: BufferGeometry): number[][] {
  const cached = cache.get(geometry);
  if (cached) return cached;
  const count = geometry.attributes.position?.count ?? 0;
  const sets: Array<Set<number>> = Array.from({ length: count }, () => new Set<number>());
  const connect = (a: number, b: number) => {
    if (a === b || a < 0 || b < 0 || a >= count || b >= count) return;
    sets[a].add(b);
    sets[b].add(a);
  };
  const index = geometry.index;
  const total = index ? index.count : count;
  for (let i = 0; i + 2 < total; i += 3) {
    const a = index ? index.getX(i) : i;
    const b = index ? index.getX(i + 1) : i + 1;
    const c = index ? index.getX(i + 2) : i + 2;
    connect(a, b); connect(b, c); connect(c, a);
  }
  const result = sets.map((set) => [...set]);
  cache.set(geometry, result);
  return result;
}
