/** Tipos de esqueleto usados para recomendar/compatibilizar animações. */

export type SkeletonKind = "humanoid" | "quadruped" | "bird" | "other";

/** Tipo dos rigs do catálogo Mesh2Motion. */
export const RIG_KIND: Record<string, SkeletonKind> = {
  human: "humanoid",
  horse: "quadruped",
  fox: "quadruped",
  kaiju: "quadruped",
  bird: "bird",
  dragon: "other",
  spider: "other",
  snake: "other",
  shark: "other",
};

export const KIND_LABEL: Record<SkeletonKind, string> = {
  humanoid: "humanoide",
  quadruped: "quadrúpede",
  bird: "ave",
  other: "desconhecido",
};

export function compatibleRigs<T extends { id: string }>(
  rigs: T[],
  kind: SkeletonKind | null
): T[] {
  if (!kind) return [];
  return rigs.filter((rig) => RIG_KIND[rig.id] === kind);
}

export function isCompatibleRig(rigId: string, kind: SkeletonKind | null): boolean {
  return !!kind && RIG_KIND[rigId] === kind;
}
