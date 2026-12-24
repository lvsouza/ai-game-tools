type Disposable = { dispose: () => void };

function asDisposable(value: unknown): Disposable | null {
  if (value === null || (typeof value !== "object" && typeof value !== "function")) {
    return null;
  }
  const dispose = (value as { dispose?: unknown }).dispose;
  return typeof dispose === "function" ? (value as Disposable) : null;
}

function safeDispose(value: unknown): void {
  const disposable = asDisposable(value);
  if (!disposable) return;
  try {
    disposable.dispose();
  } catch {
    /* cleanup must never break unmounting the preview */
  }
}

/** Disposes a Material, Material[] or any nested mix; ignores non-disposable values. */
export function disposeMaterial(value: unknown, seen = new Set<unknown>()): void {
  if (value === null || value === undefined) return;
  if (Array.isArray(value)) {
    for (const item of value) disposeMaterial(item, seen);
    return;
  }
  if (seen.has(value)) return;
  seen.add(value);
  const material = asDisposable(value);
  if (!material) return;
  try {
    material.dispose();
  } catch {
    /* ignore */
  }
}

/**
 * Safely disposes geometries and materials in an Object3D tree (including the
 * shading clay/original materials kept in userData and non-standard material
 * values that may come from imported GLBs).
 */
export function disposeObjectTree(root: { traverse?: (callback: (object: unknown) => void) => void } | null | undefined): void {
  if (!root || typeof root.traverse !== "function") return;
  const seenMaterials = new Set<unknown>();
  root.traverse((object) => {
    const record = object as {
      geometry?: unknown;
      material?: unknown;
      userData?: Record<string, unknown>;
    };
    safeDispose(record.geometry);
    disposeMaterial(record.material, seenMaterials);
    if (record.userData) {
      disposeMaterial(record.userData.stageOriginalMaterial, seenMaterials);
      disposeMaterial(record.userData.stageClayMaterial, seenMaterials);
    }
  });
}
