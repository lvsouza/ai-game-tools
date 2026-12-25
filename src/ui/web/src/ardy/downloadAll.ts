import { api } from "../api/client";
import { ardyStore } from "./ardyStore";
import { exportArdyGlb } from "./exportGlb";
import {
  flushArdySession,
  jobSessionKey,
  readLocalSession,
} from "./session";
import type { ArdyAnimation, ArdyClip, ArdyGroundAlignment } from "./types";

interface EditorAnimationLike {
  id?: string;
  name?: string;
  clip?: ArdyClip | null;
}

export interface ArdyDownloadAllResult {
  blob: Blob;
  filename: string;
  count: number;
}

function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function downloadAllArdyAnimations(
  jobId: string,
  options?: { onProgress?: (message: string) => void }
): Promise<ArdyDownloadAllResult> {
  if (ardyStore.getSnapshot().editorJobId === jobId) {
    await flushArdySession();
  }
  const data = await api.getArdyEditor(jobId);
  const local = readLocalSession(jobSessionKey(jobId));
  const useLocal =
    local &&
    Number(local.updatedAt || 0) >= Number(data.updatedAt || 0) &&
    Array.isArray(local.animations);
  const animationsSource: EditorAnimationLike[] = useLocal
    ? local!.animations
    : ((data.editorState?.animations || []) as EditorAnimationLike[]);
  const ground: Partial<ArdyGroundAlignment> | undefined = useLocal
    ? local!.groundAlignment
    : data.editorState?.groundAlignment;
  const targetMeta = useLocal ? local!.targetMeta : data.targetMeta;
  const targetName =
    targetMeta?.name ||
    String(data.targetPath || "").split("/").pop() ||
    "model.glb";
  const selected = animationsSource.filter(
    (animation): animation is EditorAnimationLike & { clip: ArdyClip } =>
      Boolean(animation.clip)
  );
  if (selected.length === 0) {
    throw new Error("No generated animations to download.");
  }
  const animations = selected.map((animation) => ({
    name: String(
      animation.name || animation.clip.actionName || "Animation"
    ),
    clip: animation.clip,
  })) as Array<Pick<ArdyAnimation, "name" | "clip">>;
  const blob = await exportArdyGlb({
    targetUrl: `/api/jobs/${encodeURIComponent(jobId)}/inputs/target`,
    targetName,
    animations,
    alignGround: Boolean(ground?.enabled),
    onProgress: options?.onProgress,
  });
  const base =
    targetName.replace(/\.(glb|gltf|fbx)$/i, "") || "model";
  return {
    blob,
    filename: `${base}-animations.glb`,
    count: selected.length,
  };
}

export async function downloadAllArdyAnimationsAndDownload(
  jobId: string,
  options?: { onProgress?: (message: string) => void }
): Promise<ArdyDownloadAllResult> {
  const result = await downloadAllArdyAnimations(jobId, options);
  triggerBlobDownload(result.blob, result.filename);
  return result;
}
