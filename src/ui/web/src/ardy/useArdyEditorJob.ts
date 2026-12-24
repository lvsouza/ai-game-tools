import { useEffect, useRef } from "react";
import { api, ApiError } from "../api/client";
import type { JobSnapshot } from "../types";
import { useWorkspace } from "../state/store";
import { ardyStore } from "./ardyStore";
import type { AnimationStatus, ArdyJobVariation } from "./types";

interface ReportClip {
  id?: string;
  index?: number;
  name?: string;
  action?: string;
  gltf_animation?: string | null;
  npz?: string | null;
  frames?: number;
  fps?: number;
  duration?: number;
  mapping?: Record<string, string>;
}

interface DraftReport {
  fps?: number;
  clips?: ReportClip[];
  mapping?: Record<string, string>;
}

function reportMessage(job: JobSnapshot): string {
  if (job.error) return job.error;
  const lines = job.log
    .filter((entry) => !entry.progress && entry.stream === "stderr")
    .map((entry) => entry.text.trim())
    .filter(Boolean);
  return lines[lines.length - 1] || "";
}

/**
 * Polls the single ARDY editor job and reconciles its FIFO variations with
 * the animation tabs. New variations appended to the same job are picked up
 * automatically while the editor is open.
 */
export function useArdyEditorJob(jobId: string | null): void {
  const { refreshJobs, toast, t, selectJob } = useWorkspace();
  const processedRef = useRef<Set<string>>(new Set());
  const activeSeenRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!jobId) return;
    processedRef.current.clear();
    activeSeenRef.current.clear();
    let stopped = false;
    let timer: number | undefined;

    const schedule = (delay: number) => {
      if (stopped) return;
      if (timer !== undefined) window.clearTimeout(timer);
      timer = window.setTimeout(() => void poll(), delay);
    };

    const poll = async () => {
      try {
        const job = await api.getJob(jobId);
        if (stopped) return;
        const variations = ((job as JobSnapshot & { variations?: ArdyJobVariation[] }).variations ||
          []) as ArdyJobVariation[];

        for (const variation of variations) {
          const key = `${jobId}:${variation.seq}`;
          const animationId = variation.animation_id;
          if (!animationId) {
            if (variation.status === "queued" || variation.status === "running") {
              activeSeenRef.current.add(key);
            }
            if (variation.kind === "export" && !processedRef.current.has(key)) {
              const live =
                activeSeenRef.current.has(key) ||
                Boolean(ardyStore.getSnapshot().jobProgress);
              if (variation.status === "done") {
                processedRef.current.add(key);
                const exportReady = job.artifacts.some(
                  (item) => item.type === "model" && !item.internal
                );
                ardyStore.setFinalExportReady(exportReady);
                if (live) {
                  ardyStore.setJobProgress(null);
                  ardyStore.setViewMode("preview");
                  void refreshJobs();
                  toast(t("Export ready."), "ok");
                  selectJob(jobId, { preserveForm: true });
                }
              } else if (
                variation.status === "error" ||
                variation.status === "canceled" ||
                variation.status === "interrupted"
              ) {
                processedRef.current.add(key);
                if (live) {
                  ardyStore.setJobProgress(null);
                  void refreshJobs();
                  toast(
                    variation.error ||
                      reportMessage(job) ||
                      t("Export variation failed."),
                    "error"
                  );
                }
              }
            }
            continue;
          }
          const snapshot = ardyStore.getSnapshot();
          const animation = snapshot.animations.find((item) => item.id === animationId);
          if (!animation) continue;
          if (variation.status === "queued" || variation.status === "running") {
            activeSeenRef.current.add(key);
            const nextStatus: AnimationStatus =
              variation.status === "running" ? "generating" : "queued";
            if (
              animation.pendingVariationSeq === variation.seq &&
              animation.status !== nextStatus
            ) {
              ardyStore.applyVariationStatus(animationId, variation.seq, nextStatus);
            }
            continue;
          }
          if (variation.status === "done") {
            const matchingDraft = job.artifacts.find(
              (item) =>
                item.variation === variation.seq &&
                item.type === "model" &&
                item.internal
            );
            const clipMatchesArtifact =
              !matchingDraft || animation.clip?.artifactUrl === matchingDraft.url;
            if (
              animation.clip &&
              animation.clip.variationId > variation.seq
            ) {
              processedRef.current.add(key);
              continue;
            }
            if (
              animation.clip &&
              animation.clip.variationId === variation.seq &&
              clipMatchesArtifact
            ) {
              processedRef.current.add(key);
              if (animation.pendingVariationSeq === variation.seq) {
                ardyStore.applyVariationStatus(animationId, variation.seq, "ready");
              }
              continue;
            }
            if (processedRef.current.has(key)) continue;
            const live =
              animation.pendingVariationSeq === variation.seq ||
              animation.status === "queued" ||
              animation.status === "generating";
            const variationArtifacts = job.artifacts.filter(
              (item) => item.variation === variation.seq
            );
            const reportArtifact =
              variationArtifacts.find((item) =>
                /\.report\.json$/i.test(item.name)
              ) ||
              variationArtifacts.find(
                (item) =>
                  /\.json$/i.test(item.name) &&
                  !/manifest/i.test(item.name)
              );
            const draftArtifact =
              variationArtifacts.find(
                (item) => item.type === "model" && item.internal
              ) ||
              variationArtifacts.find((item) => /\.glb$/i.test(item.name));
            if (!reportArtifact || !draftArtifact) {
              processedRef.current.add(key);
              ardyStore.applyVariationStatus(
                animationId,
                variation.seq,
                "error",
                t("The ARDY variation finished without a draft report.")
              );
              toast(t("The ARDY variation finished without a draft report."), "error");
              continue;
            }
            const response = await fetch(reportArtifact.url);
            if (!response.ok) {
              processedRef.current.add(key);
              ardyStore.applyVariationStatus(
                animationId,
                variation.seq,
                "error",
                t("Could not read the draft report.")
              );
              toast(t("Could not read the draft report."), "error");
              continue;
            }
            const report = (await response.json()) as DraftReport;
            const clips = report.clips || [];
            const clipIndex = clips.findIndex((item) => item.id === animationId);
            if (clipIndex < 0) {
              processedRef.current.add(key);
              ardyStore.applyVariationStatus(
                animationId,
                variation.seq,
                "error",
                t("The variation report does not contain this animation.")
              );
              if (live) {
                toast(t("The variation report does not contain this animation."), "error");
              }
              continue;
            }
            const clip = clips[clipIndex];
            if (!clip) {
              processedRef.current.add(key);
              ardyStore.applyVariationStatus(
                animationId,
                variation.seq,
                "error",
                t("No clip was returned for this animation.")
              );
              if (live) {
                toast(t("No clip was returned for this animation."), "error");
              }
              continue;
            }
            const fps = Number(clip.fps) || Number(report.fps) || snapshot.fps;
            const sourceDurationFrames = Math.max(
              1,
              Math.round(
                Number(clip.frames) ||
                  Number(clip.duration || snapshot.fps * 5) * fps
              )
            );
            processedRef.current.add(key);
            ardyStore.completeVariation(animationId, variation.seq, {
              animationId,
              variationId: variation.seq,
              jobId,
              artifactUrl: draftArtifact.url,
              artifactPath: draftArtifact.path || null,
              actionName: clip.action || clip.name || `clip-${variation.seq}`,
              gltfAnimation: clip.gltf_animation || null,
              sourceIndex: Number.isFinite(clip.index)
                ? Number(clip.index)
                : clipIndex,
              npzPath: clip.npz || null,
              sourceDurationFrames,
              fps,
              boneMap:
                clip.mapping && typeof clip.mapping === "object"
                  ? clip.mapping
                  : report.mapping && typeof report.mapping === "object"
                    ? report.mapping
                    : undefined,
            });
            if (live) {
              void refreshJobs();
              toast(
                t("Animation \"{name}\" generated.", {
                  name:
                    ardyStore.getSnapshot().animations.find((item) => item.id === animationId)
                      ?.name || animation.name,
                }),
                "ok"
              );
            }
            continue;
          }
          if (
            variation.status === "error" ||
            variation.status === "canceled" ||
            variation.status === "interrupted"
          ) {
            if (processedRef.current.has(key)) continue;
            processedRef.current.add(key);
            const live =
              animation.pendingVariationSeq === variation.seq ||
              animation.status === "queued" ||
              animation.status === "generating";
            ardyStore.applyVariationStatus(
              animationId,
              variation.seq,
              variation.status === "canceled" ? "canceled" : "error",
              variation.error ||
                reportMessage(job) ||
                t("Animation generation failed.")
            );
            if (live) {
              void refreshJobs();
              toast(
                variation.error || reportMessage(job) || t("Animation generation failed."),
                "error"
              );
            }
          }
        }

        const running = variations.find((variation) => variation.status === "running");
        if (running) {
          const phase = job.progress?.phase || job.progress?.step || "";
          ardyStore.setJobProgress(String(phase || t("Generating…")));
        } else if (variations.some((variation) => variation.status === "queued")) {
          ardyStore.setJobProgress(t("Waiting in queue"));
        } else {
          ardyStore.setJobProgress(null);
        }

        const latest = ardyStore.getSnapshot();
        const localPending = latest.animations.some(
          (animation) =>
            animation.pendingVariationSeq !== null &&
            animation.pendingVariationSeq !== undefined &&
            !processedRef.current.has(`${jobId}:${animation.pendingVariationSeq}`)
        );
        const remotePending = variations.some(
          (variation) =>
            variation.status === "queued" || variation.status === "running"
        );
        schedule(localPending || remotePending ? 1000 : 2500);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          ardyStore.setEditorJob(null);
          ardyStore.setJobProgress(null);
          return;
        }
        schedule(1800);
      }
    };

    void poll();
    return () => {
      stopped = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [jobId, refreshJobs, toast, t, selectJob]);
}
