import type { ArdyAnimation, ArdyEditorState, ArdyGroundAlignment } from "./types";

export const ARDY_SESSION_VERSION = 3;
const SESSION_PREFIX = "aigametools.ardy.session.v3:";
const ACTIVE_KEY = "aigametools.ardy.active.v3";

export interface ArdyStoredSession {
  version: number;
  key: string;
  jobId: string | null;
  targetPath: string;
  targetMeta: { path: string; name: string; size: number };
  settings: Record<string, unknown>;
  fps: number;
  viewMode: "editor" | "preview";
  editorOpen: boolean;
  activeAnimationId: string | null;
  animations: ArdyAnimation[];
  groundAlignment: ArdyGroundAlignment;
  updatedAt: number;
}

export interface ArdyActivePointer {
  key: string;
  jobId: string | null;
  targetPath: string;
  viewMode: "editor" | "preview";
  updatedAt: number;
}

export function jobSessionKey(jobId: string): string {
  return `${SESSION_PREFIX}job:${jobId}`;
}

export function draftSessionKey(targetPath: string): string {
  return `${SESSION_PREFIX}draft:${targetPath}`;
}

export function readLocalSession(key: string): ArdyStoredSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as ArdyStoredSession;
    if (!parsed || !Array.isArray(parsed.animations)) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function saveLocalSession(session: ArdyStoredSession): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(session.key, JSON.stringify(session));
  } catch {
    /* storage unavailable */
  }
}

export function readActivePointer(): ArdyActivePointer | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(ACTIVE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as ArdyActivePointer;
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

export function writeActivePointer(pointer: ArdyActivePointer): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(ACTIVE_KEY, JSON.stringify(pointer));
  } catch {
    /* ignore */
  }
}

export function clearActivePointer(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(ACTIVE_KEY);
  } catch {
    /* ignore */
  }
}

export function sessionFromServer(
  jobId: string,
  data: {
    targetPath?: string;
    targetMeta?: { path?: string; name?: string; size?: number };
    fps?: number;
    editorState?: ArdyEditorState;
    settings?: Record<string, unknown>;
    updatedAt?: number;
  },
  viewMode: "editor" | "preview" = "editor"
): ArdyStoredSession | null {
  if (!data.editorState || !Array.isArray(data.editorState.animations)) return null;
  const targetPath = String(data.targetPath || "");
  const meta = data.targetMeta || {};
  return {
    version: ARDY_SESSION_VERSION,
    key: jobSessionKey(jobId),
    jobId,
    targetPath,
    targetMeta: {
      path: String(meta.path || targetPath),
      name: String(meta.name || targetPath.split("/").pop() || "model.glb"),
      size: Number(meta.size) || 0,
    },
    settings: data.settings || {},
    fps: Number(data.editorState.fps) || Number(data.fps) || 30,
    viewMode,
    editorOpen: true,
    activeAnimationId: data.editorState.activeAnimationId || null,
    animations: (data.editorState.animations || []) as ArdyAnimation[],
    groundAlignment: {
      enabled: Boolean(data.editorState.groundAlignment?.enabled),
      offsetY: Number(data.editorState.groundAlignment?.offsetY) || 0,
    },
    updatedAt: Number(data.updatedAt) || 0,
  };
}

type FlushHandler = () => Promise<void> | void;
let flushHandler: FlushHandler | null = null;

export function registerArdySessionFlush(handler: FlushHandler | null): void {
  flushHandler = handler;
}

export async function flushArdySession(): Promise<void> {
  try {
    await flushHandler?.();
  } catch {
    /* ignore */
  }
}
