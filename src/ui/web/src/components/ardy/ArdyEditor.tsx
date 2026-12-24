import { useEffect, useState } from "react";
import { ArrowDownToLine, Footprints } from "lucide-react";
import { api, ApiError } from "../../api/client";
import { useWorkspace, useTool } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import {
  activeAnimation,
  animationIsBusy,
  animationTimelineEnd,
  buildVariationManifest,
  collectSharedArdyValues,
  uploadJsonFile,
} from "../../ardy/timeline";
import { modelFps } from "../../ardy/types";
import { flushArdySession } from "../../ardy/session";
import { ArdyViewport } from "./ArdyViewport";
import { ArdyTimeline } from "./ArdyTimeline";
import { ArdyTimelineTabs } from "./ArdyTimelineTabs";
import { ArdyTabHeader } from "./ArdyTabHeader";

export function ArdyEditor() {
  const tool = useTool("animation.ardy");
  const snapshot = useArdyStore();
  const {
    getFile,
    getValue,
    getRandomSeed,
    setValue,
    refreshJobs,
    selectJob,
    formRestoring,
    toast,
    t,
  } = useWorkspace();
  const [waypointMode, setWaypointMode] = useState(false);
  const [submittingId, setSubmittingId] = useState<string | null>(null);
  const targetMeta = tool ? getFile(tool.id, "target") : undefined;
  const targetPath = targetMeta?.path || "";
  const targetUrl = targetMeta?.blobUrl || "";
  const targetName = targetMeta?.name || "";
  const active = activeAnimation(snapshot);
  const activeBusy = animationIsBusy(active);
  const model = tool ? String(getValue(tool.id, "model") || "soma") : "soma";
  const maxPromptSecondsRaw = tool
    ? getValue(tool.id, "max_prompt_seconds")
    : 10;
  const maxPromptSecondsNumeric = Number(maxPromptSecondsRaw);
  const configuredMaxPromptSeconds =
    maxPromptSecondsRaw !== "" &&
    maxPromptSecondsRaw !== undefined &&
    maxPromptSecondsRaw !== null &&
    Number.isFinite(maxPromptSecondsNumeric) &&
    maxPromptSecondsNumeric > 0
      ? Math.min(60, maxPromptSecondsNumeric)
      : null;
  const maxPromptSeconds =
    configuredMaxPromptSeconds ?? snapshot.maxPromptSeconds ?? 10;

  useEffect(() => {
    if (!tool || formRestoring || configuredMaxPromptSeconds === null) return;
    ardyStore.setMaxPromptSeconds(configuredMaxPromptSeconds);
  }, [tool, formRestoring, configuredMaxPromptSeconds]);

  useEffect(() => {
    if (!tool || formRestoring || !snapshot.hydrated) return;
    const nextFps = modelFps(model);
    ardyStore.setTarget(targetPath || null, nextFps);
    if (targetPath && ardyStore.getSnapshot().animations.length === 0) {
      const duration = Math.max(
        0.5,
        Math.min(maxPromptSeconds, Number(getValue(tool.id, "duration")) || 5)
      );
      ardyStore.addAnimation(duration);
    }
    if (
      targetPath &&
      snapshot.animations.length === 0 &&
      snapshot.fps !== nextFps
    ) {
      ardyStore.setFps(nextFps);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetPath, tool?.id, model, maxPromptSeconds, snapshot.animations.length, formRestoring, snapshot.hydrated]);

  // Playback clock for the active animation tab.
  useEffect(() => {
    if (!active?.playing) return;
    const animationId = active.id;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const delta = Math.min(0.1, (now - last) / 1000);
      last = now;
      const state = ardyStore.getSnapshot();
      const current = state.animations.find((item) => item.id === animationId);
      if (!current || !current.playing || animationIsBusy(current)) {
        if (current?.playing) ardyStore.setPlaying(false, animationId);
        return;
      }
      const end = animationTimelineEnd(state, current);
      const next = current.playheadFrame + delta * state.fps;
      if (next >= end) {
        ardyStore.setPlayhead(end, false, animationId);
        ardyStore.setPlaying(false, animationId);
        return;
      }
      ardyStore.setPlayhead(next, true, animationId);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [active?.id, active?.playing]);

  useEffect(() => {
    if (activeBusy) setWaypointMode(false);
  }, [activeBusy]);

  const deleteSelection = () => {
    const state = ardyStore.getSnapshot();
    const animation = activeAnimation(state);
    if (!animation || animationIsBusy(animation) || !state.selection) return;
    if (state.selection.kind === "prompt") {
      ardyStore.removePrompt(state.selection.id, animation.id);
    } else if (state.selection.kind === "constraint") {
      ardyStore.removeConstraint(state.selection.id, animation.id);
    }
  };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      const state = ardyStore.getSnapshot();
      const animation = activeAnimation(state);
      if (!animation || animationIsBusy(animation)) return;
      const key = event.key.toLowerCase();
      if (event.key === " ") {
        event.preventDefault();
        ardyStore.togglePlaying(animation.id);
      } else if (event.key === "ArrowLeft" || key === "j") {
        event.preventDefault();
        ardyStore.setPlayhead(
          animation.playheadFrame - (event.shiftKey ? 10 : 1),
          false,
          animation.id
        );
      } else if (event.key === "ArrowRight" || key === "k") {
        event.preventDefault();
        ardyStore.setPlayhead(
          animation.playheadFrame + (event.shiftKey ? 10 : 1),
          false,
          animation.id
        );
      } else if (event.key === "Home") {
        event.preventDefault();
        ardyStore.setPlayhead(0, false, animation.id);
      } else if (event.key === "End") {
        event.preventDefault();
        ardyStore.setPlayhead(
          animationTimelineEnd(state, animation),
          false,
          animation.id
        );
      } else if (event.key === "Delete" || event.key === "Backspace") {
        if (state.selection) {
          event.preventDefault();
          deleteSelection();
        }
      } else if (event.key === "Escape") {
        setWaypointMode(false);
        ardyStore.clearSelection();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const generateAnimation = async (animationId: string) => {
    if (!tool || submittingId) return;
    const state = ardyStore.getSnapshot();
    const animation = state.animations.find((item) => item.id === animationId);
    if (!animation || animationIsBusy(animation)) return;
    if (!animation.prompts.some((prompt) => prompt.text.trim().length > 0)) {
      toast(t("Write a prompt in the timeline first."), "error");
      return;
    }
    if (!targetPath) {
      toast(t("Upload a rigged model first."), "error");
      return;
    }
    setSubmittingId(animationId);
    try {
      const formApi = { getValue, getFile, getRandomSeed, setValue };
      const { values, missing } = collectSharedArdyValues(tool, formApi);
      if (missing.length > 0) {
        toast(
          t("Fill in the required fields: {fields}", { fields: missing.join(", ") }),
          "error"
        );
        return;
      }
      values.target = targetPath;
      ardyStore.enforceMaxPromptSeconds();
      const manifest = buildVariationManifest(
        ardyStore.getSnapshot(),
        animationId
      );
      const uploaded = await uploadJsonFile("ardy-variation.json", manifest);
      values.variation = uploaded.path;

      let job = null as Awaited<ReturnType<typeof api.createJob>> | null;
      if (state.editorJobId) {
        try {
          job = await api.appendVariation(state.editorJobId, {
            values,
            advanced: "",
          });
        } catch (error) {
          if (!(error instanceof ApiError && error.status === 404)) throw error;
          ardyStore.setEditorJob(null);
        }
      }
      if (!job) {
        job = await api.createJob({ tool: tool.id, values, advanced: "" });
        ardyStore.setEditorJob(job.id);
      }
      const variations = (
        job as typeof job & { variations?: { seq: number }[] }
      ).variations || [];
      const seq = variations.length
        ? Math.max(...variations.map((item) => item.seq))
        : 0;
      const jobId = job.id;
      ardyStore.queueVariation(animationId, seq, jobId);
      void refreshJobs();
      toast(
        state.editorJobId
          ? t("Variation queued in the editor job.")
          : t("ARDY editor job queued."),
        "ok"
      );
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    } finally {
      setSubmittingId(null);
    }
  };

  const leaveEditor = () => {
    const state = ardyStore.getSnapshot();
    ardyStore.setViewMode("preview");
    if (state.editorJobId) {
      selectJob(state.editorJobId, { preserveForm: true });
    } else {
      selectJob(null);
    }
    flushArdySession();
  };

  return (
    <section
      className="ardy-studio"
      aria-label={t("ARDY editor")}
    >
      <header className="ardy-toolbar ardy-editor-head">
        <div className="ardy-title">
          <span className="ardy-title-icon">
            <Footprints size={17} />
          </span>
          <div>
            <strong>{t("ARDY editor")}</strong>
            <span className="ardy-title-sub" title={targetName}>
              {targetName || t("Rigged model")}
            </span>
          </div>
        </div>
        <div className="ardy-editor-legend">
          <span>{t("Each tab is one named animation with its own prompts and constraints.")}</span>
          <button
            type="button"
            className={`btn subtle small ardy-tool-btn${
              snapshot.groundAlignment.enabled ? " active" : ""
            }`}
            aria-pressed={snapshot.groundAlignment.enabled}
            title={t(
              "Align to ground (manual, per session): Y up, origin at (0, 0, 0), lowest mesh point at y = 0"
            )}
            onClick={() => {
              ardyStore.setGroundAlignment(!snapshot.groundAlignment.enabled);
              flushArdySession();
            }}
          >
            <ArrowDownToLine size={14} /> {t("Align to ground")}
          </button>
          <button
            type="button"
            className="btn subtle small"
            onClick={leaveEditor}
            title={t("Leave the editor and return to the preview")}
          >
            {t("Back to preview")}
          </button>
        </div>
      </header>

      <div className="ardy-stage">
        <ArdyViewport
          targetUrl={targetUrl}
          targetName={targetName}
          waypointMode={waypointMode}
        />
        {activeBusy && (
          <div className="ardy-busy-overlay" role="status" aria-live="polite">
            <span className="spinner large" />
            <strong>
              {active?.status === "queued"
                ? t("Animation waiting in queue…")
                : t("Generating animation…")}
            </strong>
            <span>
              {snapshot.jobProgress ||
                t("The controls of this tab are locked while its variation runs.")}
            </span>
            <small>{t("You can switch tabs and keep editing the others.")}</small>
          </div>
        )}
        {!activeBusy && active && !active.clip && (
          <div className="ardy-stage-hint">
            {t(
              "Edit the prompts inline in the timeline and click \"Generate animations\" in this tab."
            )}
          </div>
        )}
      </div>

      <div className="ardy-timeline-dock">
        <ArdyTimelineTabs />
        {active && (
          <>
            <ArdyTabHeader
              animation={active}
              waypointMode={waypointMode}
              onToggleWaypoint={() => setWaypointMode((value) => !value)}
              onGenerate={(id) => void generateAnimation(id)}
              submitting={submittingId === active.id}
            />
            <ArdyTimeline />
          </>
        )}
      </div>

      <footer className="ardy-editor-footer">
        <span>
          {snapshot.animations.length
            ? t("{clips} ready clip(s) in {tabs} animation tab(s).", {
                clips: snapshot.animations.filter((item) => item.clip).length,
                tabs: snapshot.animations.length,
              })
            : t("No animations yet.")}
        </span>
        <span className="ardy-editor-footer-actions">
          {snapshot.editorJobId && (
            <span>
              {t("Editor job")}: {snapshot.editorJobId}
            </span>
          )}
          {snapshot.editorJobId && (
            <button
              type="button"
              className="btn subtle small"
              disabled={!snapshot.finalExportReady}
              title={
                snapshot.finalExportReady
                  ? t("View final GLB")
                  : t("Export the model first to view the final GLB")
              }
              onClick={() => {
                if (!snapshot.editorJobId) return;
                ardyStore.setViewMode("preview");
                selectJob(snapshot.editorJobId, { preserveForm: true });
                flushArdySession();
              }}
            >
              {t("View final GLB")}
            </button>
          )}
        </span>
      </footer>
    </section>
  );
}
