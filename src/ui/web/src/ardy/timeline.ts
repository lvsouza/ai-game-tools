import { api } from "../api/client";
import { collectValues } from "../tools/shared";
import type { FileMeta, ToolConfig } from "../types";
import { ardyStore } from "./ardyStore";
import type {
  ArdyAnimation,
  ArdyConstraint,
  ArdyPrompt,
  ArdySnapshot,
} from "./types";

export interface ArdyFormApi {
  getValue: (toolId: string, field: string) => unknown;
  getFile: (toolId: string, field: string) => FileMeta | undefined;
  getRandomSeed: (toolId: string) => boolean;
  setValue: (toolId: string, field: string, value: unknown) => void;
}

export function collectSharedArdyValues(
  tool: ToolConfig,
  form: ArdyFormApi
): { values: Record<string, unknown>; missing: string[] } {
  const { values, missing } = collectValues(
    tool,
    (field) => form.getValue(tool.id, field),
    (field) => form.getFile(tool.id, field)
  );
  delete values.prompt;
  delete values.batch;
  delete values.variation;
  delete values.timeline;
  delete values.constraints;
  if (form.getRandomSeed(tool.id)) {
    const seedField = (tool.fields || []).find((field) => field.name === "seed");
    if (seedField) {
      const seed = Math.floor(Math.random() * 2_147_483_646) + 1;
      form.setValue(tool.id, "seed", seed);
      values.seed = seed;
    }
  }
  return { values, missing };
}

export function animationDurationFrames(animation: ArdyAnimation): number {
  const ends = animation.prompts.map((prompt) => prompt.endFrame);
  const content = ends.length ? Math.max(...ends) : 0;
  return Math.max(1, Math.round(content));
}

export function animationTimelineEnd(snapshot: ArdySnapshot, animation: ArdyAnimation): number {
  const ends = [
    ...animation.prompts.map((prompt) => prompt.endFrame),
    ...animation.constraints.map((item) => item.endFrame ?? item.startFrame + 1),
    animation.clip ? animation.clip.trimOutFrame : 0,
  ];
  return Math.max(
    snapshot.fps * 10,
    Math.max(0, ...ends) + Math.round(snapshot.fps * 2)
  );
}

export function activeAnimation(snapshot: ArdySnapshot): ArdyAnimation | null {
  return (
    snapshot.animations.find((item) => item.id === snapshot.activeAnimationId) ||
    snapshot.animations[0] ||
    null
  );
}

export function animationIsBusy(animation: ArdyAnimation | null | undefined): boolean {
  if (!animation) return false;
  return (
    animation.status === "queued" ||
    animation.status === "generating" ||
    ((animation.pendingVariationSeq !== null &&
      animation.pendingVariationSeq !== undefined) &&
      animation.status !== "error" &&
      animation.status !== "canceled" &&
      animation.status !== "ready" &&
      animation.status !== "draft" &&
      animation.status !== "dirty")
  );
}

export function animationExportReady(animation: ArdyAnimation): boolean {
  return (
    Boolean(animation.clip) &&
    !animation.dirty &&
    !animationIsBusy(animation) &&
    animation.status === "ready"
  );
}

export function pendingGenerateAnimations(snapshot: ArdySnapshot): ArdyAnimation[] {
  return snapshot.animations.filter((animation) => {
    if (animationIsBusy(animation)) return false;
    const hasText = animation.prompts.some((prompt) => prompt.text.trim().length > 0);
    if (!hasText) return false;
    if (!animation.clip) return true;
    return animation.dirty || animation.status === "dirty" || animation.status === "error";
  });
}

function interpolateConstraint(
  item: ArdyConstraint,
  frame: number
): { x: number; z: number; heading: number } {
  const endFrame = item.endFrame ?? item.startFrame + 1;
  const span = Math.max(1, endFrame - item.startFrame);
  const t = Math.max(0, Math.min(1, (frame - item.startFrame) / span));
  return {
    x: item.x + ((item.endX ?? item.x) - item.x) * t,
    z: item.z + ((item.endZ ?? item.z) - item.z) * t,
    heading: item.heading + ((item.endHeading ?? item.heading) - item.heading) * t,
  };
}

function animationMarkers(
  animation: ArdyAnimation,
  fps: number
): Record<string, unknown>[] {
  const markers: Record<string, unknown>[] = [];
  for (const item of animation.constraints) {
    if (item.track === "root2d") {
      if (item.kind === "interval") {
        const endFrame = item.endFrame ?? item.startFrame + 1;
        const from = interpolateConstraint(item, item.startFrame);
        const to = interpolateConstraint(item, endFrame);
        markers.push({
          type: "root2d",
          dense: item.dense !== false,
          points: [
            {
              time: item.startFrame / fps,
              x: from.x,
              z: from.z,
              heading: from.heading,
            },
            {
              time: endFrame / fps,
              x: to.x,
              z: to.z,
              heading: to.heading,
            },
          ],
        });
      } else {
        markers.push({
          type: "root2d",
          time: item.startFrame / fps,
          x: item.x,
          z: item.z,
          heading: item.heading,
        });
      }
      continue;
    }
    if (!animation.clip?.npzPath) continue;
    const marker: Record<string, unknown> = {
      type: item.track,
      time: item.startFrame / fps,
      clip: animation.clip.npzPath,
      frame: Math.max(0, Math.round(item.clipFrame ?? 0)),
    };
    if (item.position && item.position.length === 3) {
      marker.position = [...item.position];
    }
    if (item.rotation && item.rotation.length === 4) {
      marker.rotation = [...item.rotation];
    }
    markers.push(marker);
  }
  return markers.sort((a, b) => Number(a.time || 0) - Number(b.time || 0));
}

export interface VariationManifest {
  version: number;
  kind: "generate";
  animationId: string;
  requested: string[];
  fps: number;
  maxPromptSeconds: number;
  animations: {
    id: string;
    name: string;
    fps: number;
    frames: number;
    inPlace: boolean;
    prompts: { startFrame: number; endFrame: number; text: string }[];
    markers: Record<string, unknown>[];
  }[];
  editorState: {
    version: number;
    activeAnimationId: string | null;
    fps: number;
    animations: {
      id: string;
      name: string;
      inPlace: boolean;
      prompts: ArdyPrompt[];
      constraints: ArdyConstraint[];
    }[];
    groundAlignment?: { enabled: boolean; offsetY: number };
  };
}

export function buildVariationManifest(
  snapshot: ArdySnapshot,
  animationId: string
): VariationManifest {
  const fps = snapshot.fps;
  return {
    version: 2,
    kind: "generate",
    animationId,
    requested: [animationId],
    fps,
    maxPromptSeconds: snapshot.maxPromptSeconds,
    animations: snapshot.animations.map((animation) => ({
      id: animation.id,
      name: animation.name.trim() || "Animation",
      fps,
      frames: animationDurationFrames(animation),
      inPlace: Boolean(animation.inPlace),
      prompts: animation.prompts.map((prompt) => ({
        startFrame: prompt.startFrame,
        endFrame: prompt.endFrame,
        text: prompt.text.trim(),
      })),
      markers: animationMarkers(animation, fps),
    })),
    editorState: {
      version: 1,
      activeAnimationId: snapshot.activeAnimationId,
      fps,
      animations: snapshot.animations.map((animation) => ({
        id: animation.id,
        name: animation.name,
        inPlace: Boolean(animation.inPlace),
        prompts: animation.prompts.map((prompt) => ({ ...prompt })),
        constraints: animation.constraints.map((item) => ({ ...item })),
      })),
      groundAlignment: {
        enabled: Boolean(snapshot.groundAlignment.enabled),
        offsetY: Number(snapshot.groundAlignment.offsetY) || 0,
      },
    },
  };
}

export interface FinalTimelineManifest {
  version: number;
  fps: number;
  ground_align: boolean;
  clips: {
    name: string;
    path: string;
    action: string;
    action_index: number;
    trim_in: number;
    trim_out: number;
    start: number;
  }[];
}

export function buildFinalTimeline(snapshot: ArdySnapshot): FinalTimelineManifest {
  const fps = snapshot.fps;
  return {
    version: 2,
    fps,
    ground_align: Boolean(snapshot.groundAlignment.enabled),
    clips: snapshot.animations
      .filter((animation) => Boolean(animation.clip))
      .map((animation) => {
        const clip = animation.clip!;
        const clipFps = clip.fps || fps;
        return {
          name: animation.name.trim() || clip.actionName || "Animation",
          path: String(clip.artifactPath || ""),
          action: clip.gltfAnimation || clip.actionName,
          action_index: clip.sourceIndex ?? 0,
          trim_in: clip.trimInFrame / clipFps,
          trim_out: clip.trimOutFrame / clipFps,
          start: 0,
        };
      }),
  };
}

export interface ExportVariationManifest {
  version: number;
  kind: "export";
  timeline: FinalTimelineManifest;
}

export function buildExportVariationManifest(snapshot: ArdySnapshot): ExportVariationManifest {
  return {
    version: 2,
    kind: "export",
    timeline: buildFinalTimeline(snapshot),
  };
}

export async function uploadJsonFile(
  filename: string,
  data: unknown
): Promise<{ path: string; name: string; size: number }> {
  const blob = new Blob([JSON.stringify(data)], { type: "application/json" });
  return api.upload(blob, filename);
}

export function activePromptAt(
  animation: ArdyAnimation | null,
  frame: number
): ArdyPrompt | null {
  if (!animation) return null;
  return (
    animation.prompts.find(
      (prompt) => frame >= prompt.startFrame && frame < prompt.endFrame
    ) || null
  );
}

export interface SelectedItems {
  prompt: ArdyPrompt | null;
  constraint: ArdyConstraint | null;
}

export function selectedItems(snapshot: ArdySnapshot): SelectedItems {
  const animation = activeAnimation(snapshot);
  if (!animation || !snapshot.selection) return { prompt: null, constraint: null };
  if (snapshot.selection.kind === "prompt") {
    return {
      prompt: animation.prompts.find((item) => item.id === snapshot.selection?.id) || null,
      constraint: null,
    };
  }
  if (snapshot.selection.kind === "constraint") {
    return {
      prompt: null,
      constraint:
        animation.constraints.find((item) => item.id === snapshot.selection?.id) || null,
    };
  }
  return { prompt: null, constraint: null };
}

export function syncArdyFpsFromForm(tool: ToolConfig | null, form: ArdyFormApi): void {
  if (!tool) return;
  const model = String(form.getValue(tool.id, "model") || "soma");
  ardyStore.setFps(ardyStore.defaultFpsForModel(model));
}
