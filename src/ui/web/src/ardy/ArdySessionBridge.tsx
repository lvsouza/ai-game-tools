import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import { ardyStore } from "./ardyStore";
import { useArdyStore } from "./useArdy";
import {
  clearActivePointer,
  draftSessionKey,
  jobSessionKey,
  readActivePointer,
  readLocalSession,
  registerArdySessionFlush,
  saveLocalSession,
  sessionFromServer,
  writeActivePointer,
  type ArdyStoredSession,
} from "./session";
import type { ArdySnapshot } from "./types";

const EXCLUDED_SETTINGS = new Set([
  "prompt",
  "batch",
  "variation",
  "animation",
  "editor_manifest",
  "append_job",
]);

export function ArdySessionBridge() {
  const { config, loadingConfig, getValue, getFile, setValue, setFile, selectedJobId } =
    useWorkspace();
  const snapshot = useArdyStore();
  const [booted, setBooted] = useState(false);
  const bootedRef = useRef(false);
  const lastDraftRef = useRef<string | null>(null);
  const timerRef = useRef<number | null>(null);
  const latestRef = useRef<{ snapshot: ArdySnapshot }>({ snapshot });
  latestRef.current = { snapshot };

  const applySessionForm = (session: ArdyStoredSession, toolId: string, jobId?: string | null) => {
    const tool = config?.tools?.[toolId];
    if (!tool) return;
    for (const field of tool.fields || []) {
      if (field.type === "file" || field.hidden || EXCLUDED_SETTINGS.has(field.name)) continue;
      if (session.settings && Object.prototype.hasOwnProperty.call(session.settings, field.name)) {
        setValue(toolId, field.name, session.settings[field.name]);
      }
    }
    const meta = session.targetMeta;
    if (meta?.path) {
      const blobUrl = jobId
        ? `/api/jobs/${encodeURIComponent(jobId)}/inputs/target`
        : `/api/workspace/file?path=${encodeURIComponent(meta.path)}`;
      setFile(toolId, "target", {
        path: meta.path,
        name: meta.name || meta.path.split("/").pop() || "model.glb",
        size: Number(meta.size) || 0,
        blobUrl,
      });
    }
  };

  // Boot: restore the last active session (local cache first, then server).
  useEffect(() => {
    if (loadingConfig || !config || bootedRef.current) return;
    const toolId = "animation.ardy";
    if (!config.tools?.[toolId]) {
      bootedRef.current = true;
      setBooted(true);
      ardyStore.setHydrated(true);
      return;
    }
    let cancelled = false;
    (async () => {
      const urlJobId = new URLSearchParams(window.location.search).get("jobid");
      const active = readActivePointer();
      const sameRoute =
        !urlJobId || !active?.jobId || active.jobId === urlJobId;
      let restored = false;
      if (active && sameRoute) {
        const session = readLocalSession(active.key);
        if (session) {
          const viewMode = active.viewMode || session.viewMode || "preview";
          applySessionForm(session, toolId, session.jobId);
          ardyStore.hydrateSession({
            targetPath: session.targetPath,
            editorJobId: session.jobId,
            fps: session.fps,
            viewMode,
            editorOpen: session.editorOpen,
            activeAnimationId: session.activeAnimationId,
            animations: session.animations,
            groundAlignment: session.groundAlignment,
          });
          restored = true;
          if (session.jobId) {
            api
              .getArdyEditor(session.jobId)
              .then((data) => {
                if (cancelled) return;
                if (
                  (data.artifacts || []).some(
                    (item) => item.type === "model" && !item.internal
                  )
                ) {
                  ardyStore.setFinalExportReady(true);
                }
                const serverUpdated = Number(data.updatedAt) || 0;
                if (serverUpdated <= Number(session.updatedAt) || !data.editorState) return;
                const fresh = sessionFromServer(session.jobId as string, data, viewMode);
                if (!fresh) return;
                const current = ardyStore.getSnapshot();
                if (current.editorJobId !== session.jobId) return;
                applySessionForm(fresh, toolId, session.jobId);
                ardyStore.hydrateSession({
                  targetPath: fresh.targetPath,
                  editorJobId: session.jobId,
                  fps: fresh.fps,
                  viewMode,
                  editorOpen: fresh.editorOpen,
                  activeAnimationId: fresh.activeAnimationId,
                  animations: fresh.animations,
                  groundAlignment: fresh.groundAlignment,
                });
              })
              .catch(() => undefined);
          }
        } else if (active.jobId && active.jobId === urlJobId) {
          try {
            const data = await api.getArdyEditor(active.jobId);
            if (!cancelled && data.editorState) {
              if (
                (data.artifacts || []).some(
                  (item) => item.type === "model" && !item.internal
                )
              ) {
                ardyStore.setFinalExportReady(true);
              }
              const fresh = sessionFromServer(active.jobId, data, active.viewMode || "editor");
              if (fresh) {
                applySessionForm(fresh, toolId, active.jobId);
                ardyStore.hydrateSession({
                  targetPath: fresh.targetPath,
                  editorJobId: active.jobId,
                  fps: fresh.fps,
                  viewMode: fresh.viewMode,
                  editorOpen: fresh.editorOpen,
                  activeAnimationId: fresh.activeAnimationId,
                  animations: fresh.animations,
                  groundAlignment: fresh.groundAlignment,
                });
                restored = true;
              }
            }
          } catch {
            /* no server session yet */
          }
        }
      }
      if (!cancelled) {
        bootedRef.current = true;
        setBooted(true);
        if (!restored) ardyStore.setHydrated(true);
        else ardyStore.setHydrated(true);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadingConfig, config]);

  // Switching the target input restores its saved draft (when no job session is loaded).
  useEffect(() => {
    if (!booted || !snapshot.hydrated || selectedJobId) return;
    const targetPath = snapshot.targetPath;
    if (!targetPath || snapshot.editorJobId || snapshot.animations.length > 0) return;
    if (lastDraftRef.current === targetPath) return;
    lastDraftRef.current = targetPath;
    const draft = readLocalSession(draftSessionKey(targetPath));
    if (!draft || draft.targetPath !== targetPath) return;
    applySessionForm(draft, "animation.ardy", draft.jobId);
    ardyStore.hydrateSession({
      targetPath: draft.targetPath,
      editorJobId: draft.jobId,
      fps: draft.fps,
      viewMode: draft.viewMode || "preview",
      editorOpen: draft.editorOpen,
      activeAnimationId: draft.activeAnimationId,
      animations: draft.animations,
      groundAlignment: draft.groundAlignment,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [booted, snapshot.hydrated, snapshot.targetPath, snapshot.editorJobId, snapshot.animations.length, selectedJobId]);

  const buildSession = (): ArdyStoredSession | null => {
    const current = ardyStore.getSnapshot();
    if (!current.targetPath || !current.hydrated) return null;
    const tool = config?.tools?.["animation.ardy"];
    const settings: Record<string, unknown> = {};
    for (const field of tool?.fields || []) {
      if (field.type === "file" || field.hidden || EXCLUDED_SETTINGS.has(field.name)) continue;
      const value = getValue("animation.ardy", field.name);
      if (value !== undefined) settings[field.name] = value;
    }
    const meta = getFile("animation.ardy", "target");
    const targetMeta = meta?.path
      ? { path: meta.path, name: meta.name || meta.path.split("/").pop() || "model.glb", size: meta.size || 0 }
      : { path: current.targetPath, name: current.targetPath.split("/").pop() || "model.glb", size: 0 };
    const key = current.editorJobId
      ? jobSessionKey(current.editorJobId)
      : draftSessionKey(current.targetPath);
    return {
      version: 3,
      key,
      jobId: current.editorJobId,
      targetPath: current.targetPath,
      targetMeta,
      settings,
      fps: current.fps,
      viewMode: current.viewMode,
      editorOpen: current.editorOpen,
      activeAnimationId: current.activeAnimationId,
      animations: current.animations.map((animation) => ({ ...animation, playing: false })),
      groundAlignment: { ...current.groundAlignment },
      updatedAt: Date.now(),
    };
  };

  const saveSession = (keepalive = false) => {
    if (!bootedRef.current) return;
    const session = buildSession();
    if (!session) return;
    saveLocalSession(session);
    writeActivePointer({
      key: session.key,
      jobId: session.jobId,
      targetPath: session.targetPath,
      viewMode: session.viewMode,
      updatedAt: session.updatedAt,
    });
    if (session.jobId) {
      const payload = {
        editorState: {
          version: 1,
          activeAnimationId: session.activeAnimationId,
          fps: session.fps,
          animations: session.animations,
          groundAlignment: session.groundAlignment,
        },
        settings: session.settings,
        targetPath: session.targetPath,
        targetMeta: session.targetMeta,
        viewMode: session.viewMode,
        editorOpen: session.editorOpen,
        updatedAt: session.updatedAt,
      };
      void api.saveArdyEditor(session.jobId, payload, keepalive).catch(() => undefined);
    }
  };

  const saveSessionRef = useRef(saveSession);
  saveSessionRef.current = saveSession;

  useEffect(() => {
    if (!booted) return;
    registerArdySessionFlush(() => saveSessionRef.current(true));
    const onHide = () => saveSessionRef.current(true);
    const onVisibility = () => {
      if (document.visibilityState === "hidden") saveSessionRef.current(true);
    };
    window.addEventListener("pagehide", onHide);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      registerArdySessionFlush(null);
      window.removeEventListener("pagehide", onHide);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [booted]);

  useEffect(() => {
    if (!booted) return;
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      timerRef.current = null;
      saveSessionRef.current(false);
    }, 400);
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [booted, snapshot, getValue, getFile, config]);

  useEffect(() => {
    if (booted && snapshot.hydrated && !snapshot.targetPath && !snapshot.editorJobId) {
      clearActivePointer();
    }
  }, [booted, snapshot.hydrated, snapshot.targetPath, snapshot.editorJobId]);

  return null;
}
