import {
  modelFps,
  promptColor,
  type AnimationStatus,
  type ArdyAnimation,
  type ArdyClip,
  type ArdyConstraint,
  type ArdyPrompt,
  type ArdySelection,
  type ArdyEditorState,
  type ArdySnapshot,
  type GeneratedClipInfo,
} from "./types";

const STORAGE_PREFIX_V2 = "aigametools.ardy.editor.v2:";
const STORAGE_PREFIX_V1 = "aigametools.ardy.timeline.v1:";
const MIN_PROMPT_SECONDS = 0.5;
const MAX_PROMPT_SECONDS = 10;
let seq = 0;

function uid(prefix: string): string {
  seq += 1;
  return `${prefix}-${Date.now().toString(36)}-${seq.toString(36)}`;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function newAnimation(name: string, fps: number, durationSec: number): ArdyAnimation {
  const frames = Math.max(1, Math.round(fps * clamp(durationSec, MIN_PROMPT_SECONDS, MAX_PROMPT_SECONDS)));
  const prompt: ArdyPrompt = {
    id: uid("prompt"),
    startFrame: 0,
    endFrame: frames,
    text: "",
    color: promptColor(0),
  };
  return {
    id: uid("anim"),
    name,
    prompts: [prompt],
    constraints: [],
    clip: null,
    playheadFrame: 0,
    zoom: 1.15,
    pan: 0,
    playing: false,
    status: "draft",
    dirty: true,
    error: null,
    pendingVariationSeq: null,
  };
}

function emptySnapshot(): ArdySnapshot {
  return {
    targetPath: null,
    editorOpen: false,
    fps: 30,
    animations: [],
    activeAnimationId: null,
    selection: null,
    editorJobId: null,
    jobProgress: null,
    viewResultForJobId: null,
    finalExportReady: false,
  };
}

interface PersistedV2 {
  editorOpen?: boolean;
  fps?: number;
  animations?: ArdyAnimation[];
  activeAnimationId?: string | null;
  editorJobId?: string | null;
}

function storageKey(targetPath: string): string {
  return `${STORAGE_PREFIX_V2}${targetPath}`;
}

class ArdyStore {
  private state: ArdySnapshot = emptySnapshot();
  private listeners = new Set<() => void>();
  private saveTimer: number | null = null;

  getSnapshot = (): ArdySnapshot => this.state;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private emit(next: ArdySnapshot, persist = true): void {
    this.state = next;
    if (persist) this.schedulePersist();
    for (const listener of this.listeners) listener();
  }

  private schedulePersist(): void {
    if (typeof window === "undefined") return;
    if (this.saveTimer !== null) window.clearTimeout(this.saveTimer);
    this.saveTimer = window.setTimeout(() => {
      this.saveTimer = null;
      this.persistNow();
    }, 150);
  }

  private persistNow(): void {
    if (typeof window === "undefined") return;
    const targetPath = this.state.targetPath;
    if (!targetPath) return;
    const payload: PersistedV2 = {
      editorOpen: this.state.editorOpen,
      fps: this.state.fps,
      animations: this.state.animations.map((animation) => ({
        ...animation,
        playing: false,
      })),
      activeAnimationId: this.state.activeAnimationId,
      editorJobId: this.state.editorJobId,
    };
    try {
      window.localStorage.setItem(storageKey(targetPath), JSON.stringify(payload));
    } catch {
      /* storage may be unavailable */
    }
  }

  private loadPersisted(targetPath: string): PersistedV2 | null {
    if (typeof window === "undefined") return null;
    try {
      const raw = window.localStorage.getItem(storageKey(targetPath));
      if (raw) return JSON.parse(raw) as PersistedV2;
      const legacy = window.localStorage.getItem(`${STORAGE_PREFIX_V1}${targetPath}`);
      if (legacy) {
        const old = JSON.parse(legacy) as {
          prompts?: ArdyPrompt[];
          constraints?: ArdyConstraint[];
          fps?: number;
          editorOpen?: boolean;
        };
        return {
          editorOpen: Boolean(old.editorOpen),
          fps: Number(old.fps) || 30,
          animations: old.prompts?.length
            ? [
                {
                  ...newAnimation("Animation 1", Number(old.fps) || 30, 5),
                  prompts: old.prompts.map((prompt) => ({
                    id: prompt.id || uid("prompt"),
                    startFrame: Number(prompt.startFrame) || 0,
                    endFrame: Number(prompt.endFrame) || 150,
                    text: String(prompt.text || ""),
                    color: prompt.color || promptColor(0),
                  })),
                  constraints: Array.isArray(old.constraints) ? old.constraints : [],
                  dirty: true,
                  status: "dirty" as AnimationStatus,
                },
              ]
            : [],
          activeAnimationId: null,
          editorJobId: null,
        };
      }
    } catch {
      return null;
    }
    return null;
  }

  setTarget(targetPath: string | null, fpsHint?: number): void {
    if (targetPath === this.state.targetPath) {
      if (
        fpsHint &&
        this.state.animations.length === 0 &&
        fpsHint !== this.state.fps
      ) {
        this.emit({ ...this.state, fps: fpsHint });
      }
      return;
    }
    if (this.state.targetPath) this.persistNow();
    if (!targetPath) {
      this.emit(emptySnapshot(), false);
      return;
    }
    const loaded = this.loadPersisted(targetPath);
    const base = emptySnapshot();
    const animations = Array.isArray(loaded?.animations)
      ? loaded!.animations!.map((animation) => ({
          ...animation,
          prompts: Array.isArray(animation.prompts) ? animation.prompts : [],
          constraints: Array.isArray(animation.constraints) ? animation.constraints : [],
          clip: animation.clip || null,
          playing: false,
        }))
      : [];
    const activeId =
      (loaded?.activeAnimationId &&
        animations.some((item) => item.id === loaded.activeAnimationId)
        ? loaded.activeAnimationId
        : animations[0]?.id) || null;
    const next: ArdySnapshot = {
      ...base,
      targetPath,
      editorOpen: Boolean(loaded?.editorOpen) || animations.length > 0,
      fps: Number(loaded?.fps) || fpsHint || 30,
      animations,
      activeAnimationId: activeId,
      editorJobId: typeof loaded?.editorJobId === "string" ? loaded.editorJobId : null,
      viewResultForJobId: null,
      finalExportReady: false,
    };
    this.emit(next, false);
  }

  setFps(fps: number): void {
    if (!Number.isFinite(fps) || fps <= 0 || fps === this.state.fps) return;
    this.emit({ ...this.state, fps });
  }

  setEditorOpen(open: boolean): void {
    if (this.state.editorOpen === open) return;
    if (!open) {
      this.pauseAll();
    }
    this.emit({ ...this.state, editorOpen: open });
  }

  // -------------------------------------------------------------- animations
  get activeAnimation(): ArdyAnimation | null {
    return (
      this.state.animations.find((item) => item.id === this.state.activeAnimationId) ||
      null
    );
  }

  addAnimation(defaultDurationSec = 5): ArdyAnimation {
    const fps = this.state.fps;
    const names = new Set(this.state.animations.map((item) => item.name.toLowerCase()));
    let index = this.state.animations.length + 1;
    let name = `Animation ${index}`;
    while (names.has(name.toLowerCase())) {
      index += 1;
      name = `Animation ${index}`;
    }
    const animation = newAnimation(name, fps, defaultDurationSec);
    const animations = [...this.state.animations, animation];
    this.emit({
      ...this.state,
      animations,
      activeAnimationId: animation.id,
      selection: null,
    });
    return animation;
  }

  renameAnimation(id: string, name: string): void {
    const animations = this.state.animations.map((animation) => {
      if (animation.id !== id) return animation;
      const trimmed = name.trim() || animation.name;
      return { ...animation, name: trimmed };
    });
    this.emit({ ...this.state, animations });
  }

  removeAnimation(id: string): void {
    if (this.state.animations.length <= 1) return;
    const remaining = this.state.animations.filter((animation) => animation.id !== id);
    let activeId = this.state.activeAnimationId;
    let selection = this.state.selection;
    if (activeId === id) {
      activeId = remaining[remaining.length - 1]?.id || null;
      selection = null;
    }
    this.emit({
      ...this.state,
      animations: remaining,
      activeAnimationId: activeId,
      selection,
    });
  }

  selectAnimation(id: string): void {
    if (!this.state.animations.some((animation) => animation.id === id)) return;
    if (this.state.activeAnimationId === id) return;
    const animations = this.state.animations.map((animation) =>
      animation.id === this.state.activeAnimationId ? { ...animation, playing: false } : animation
    );
    this.emit({
      ...this.state,
      animations,
      activeAnimationId: id,
      selection: null,
    });
  }

  private updateAnimation(
    id: string | null | undefined,
    updater: (animation: ArdyAnimation) => ArdyAnimation,
    persist = true
  ): void {
    const targetId = id || this.state.activeAnimationId;
    if (!targetId) return;
    let changed = false;
    const animations = this.state.animations.map((animation) => {
      if (animation.id !== targetId) return animation;
      const next = updater(animation);
      if (next !== animation) changed = true;
      return next;
    });
    if (!changed) return;
    this.emit({ ...this.state, animations }, persist);
  }

  markDirty(animation: ArdyAnimation): ArdyAnimation {
    const busy =
      animation.status === "queued" ||
      animation.status === "generating" ||
      (animation.pendingVariationSeq !== null &&
        animation.pendingVariationSeq !== undefined);
    const status: AnimationStatus = busy ? animation.status : "dirty";
    return { ...animation, dirty: true, status, error: null };
  }

  private pauseAll(): void {
    const animations = this.state.animations.map((animation) =>
      animation.playing ? { ...animation, playing: false } : animation
    );
    this.emit({ ...this.state, animations }, false);
  }

  // ----------------------------------------------------------------- prompts
  addPrompt(animationId?: string, startFrame?: number, durationSec = 5): ArdyPrompt | null {
    const targetId = animationId || this.state.activeAnimationId;
    const animation = this.state.animations.find((item) => item.id === targetId);
    if (!animation) return null;
    const frameCount = Math.max(
      1,
      Math.round(
        clamp(durationSec, MIN_PROMPT_SECONDS, MAX_PROMPT_SECONDS) * this.state.fps
      )
    );
    const lastEnd = animation.prompts.reduce(
      (max, prompt) => Math.max(max, prompt.endFrame),
      0
    );
    const start =
      startFrame !== undefined
        ? Math.max(0, Math.round(startFrame))
        : Math.max(Math.round(animation.playheadFrame), lastEnd);
    const prompt: ArdyPrompt = {
      id: uid("prompt"),
      startFrame: start,
      endFrame: start + frameCount,
      text: "",
      color: promptColor(animation.prompts.length),
    };
    const nextAnimation = this.markDirty({
      ...animation,
      prompts: [...animation.prompts, prompt],
    });
    const animations = this.state.animations.map((item) =>
      item.id === animation.id ? nextAnimation : item
    );
    this.emit({
      ...this.state,
      animations,
      selection: { kind: "prompt", id: prompt.id },
    });
    return prompt;
  }

  updatePrompt(
    id: string,
    patch: Partial<ArdyPrompt>,
    animationId?: string
  ): void {
    this.updateAnimation(animationId, (animation) => {
      const old = animation.prompts.find((prompt) => prompt.id === id);
      if (!old) return animation;
      const fps = this.state.fps;
      const minFrames = Math.max(1, Math.round(fps * MIN_PROMPT_SECONDS));
      const maxFrames = Math.max(minFrames, Math.round(fps * MAX_PROMPT_SECONDS));
      const start =
        patch.startFrame !== undefined
          ? Math.max(0, Math.round(patch.startFrame))
          : old.startFrame;
      let end =
        patch.endFrame !== undefined ? Math.round(patch.endFrame) : old.endFrame;
      end = clamp(end, start + minFrames, start + maxFrames);
      const next: ArdyPrompt = {
        ...old,
        ...patch,
        startFrame: start,
        endFrame: end,
      };
      const changedText = next.text !== old.text;
      const changedTiming = next.startFrame !== old.startFrame || next.endFrame !== old.endFrame;
      const prompts = animation.prompts.map((prompt) => (prompt.id === id ? next : prompt));
      return changedText || changedTiming
        ? this.markDirty({ ...animation, prompts })
        : { ...animation, prompts };
    });
  }

  movePrompt(id: string, startFrame: number, animationId?: string): void {
    const animation = animationId
      ? this.state.animations.find((item) => item.id === animationId)
      : this.activeAnimation;
    const prompt = animation?.prompts.find((item) => item.id === id);
    if (!prompt) return;
    const duration = prompt.endFrame - prompt.startFrame;
    this.updatePrompt(
      id,
      { startFrame: Math.max(0, Math.round(startFrame)), endFrame: Math.max(0, Math.round(startFrame)) + duration },
      animation?.id
    );
  }

  removePrompt(id: string, animationId?: string): void {
    const targetId = animationId || this.state.activeAnimationId;
    const animation = this.state.animations.find((item) => item.id === targetId);
    if (!animation) return;
    const prompts = animation.prompts.filter((prompt) => prompt.id !== id);
    const nextAnimation = this.markDirty({ ...animation, prompts });
    const animations = this.state.animations.map((item) =>
      item.id === animation.id ? nextAnimation : item
    );
    const selection =
      this.state.selection?.kind === "prompt" && this.state.selection.id === id
        ? null
        : this.state.selection;
    this.emit({ ...this.state, animations, selection });
  }

  splitPrompt(id: string, frame: number, animationId?: string): void {
    this.updateAnimation(animationId, (animation) => {
      const prompt = animation.prompts.find((item) => item.id === id);
      if (!prompt) return animation;
      const minFrames = Math.max(1, Math.round(this.state.fps * MIN_PROMPT_SECONDS));
      const split = Math.round(frame);
      if (split - prompt.startFrame < minFrames || prompt.endFrame - split < minFrames) {
        return animation;
      }
      const second: ArdyPrompt = {
        ...prompt,
        id: uid("prompt"),
        startFrame: split,
        color: promptColor(animation.prompts.length),
      };
      const prompts = animation.prompts.flatMap((item) =>
        item.id === id ? [{ ...item, endFrame: split }, second] : [item]
      );
      return this.markDirty({ ...animation, prompts });
    });
  }

  // ------------------------------------------------------------- constraints
  addConstraint(input: Omit<ArdyConstraint, "id">, animationId?: string): ArdyConstraint {
    const constraint: ArdyConstraint = { ...input, id: uid("constraint") };
    this.updateAnimation(animationId, (animation) => {
      const next = { ...constraint };
      next.startFrame = Math.max(0, Math.round(next.startFrame));
      if (next.kind === "interval") {
        next.endFrame = Math.max(
          next.startFrame + 1,
          Math.round(next.endFrame ?? next.startFrame + 1)
        );
      } else {
        next.endFrame = undefined;
      }
      return this.markDirty({
        ...animation,
        constraints: [...animation.constraints, next],
      });
    });
    this.select({ kind: "constraint", id: constraint.id });
    return constraint;
  }

  updateConstraint(
    id: string,
    patch: Partial<ArdyConstraint>,
    animationId?: string
  ): void {
    this.updateAnimation(animationId, (animation) => {
      let found = false;
      const constraints = animation.constraints.map((item) => {
        if (item.id !== id) return item;
        found = true;
        const next: ArdyConstraint = { ...item, ...patch };
        next.startFrame = Math.max(0, Math.round(next.startFrame));
        if (next.kind === "interval") {
          next.endFrame = Math.max(
            next.startFrame + 1,
            Math.round(next.endFrame ?? next.startFrame + 1)
          );
        } else {
          next.endFrame = undefined;
        }
        return next;
      });
      if (!found) return animation;
      return this.markDirty({ ...animation, constraints });
    });
  }

  removeConstraint(id: string, animationId?: string): void {
    const targetId = animationId || this.state.activeAnimationId;
    const animation = this.state.animations.find((item) => item.id === targetId);
    if (!animation) return;
    const constraints = animation.constraints.filter((item) => item.id !== id);
    const nextAnimation = this.markDirty({ ...animation, constraints });
    const animations = this.state.animations.map((item) =>
      item.id === animation.id ? nextAnimation : item
    );
    const selection =
      this.state.selection?.kind === "constraint" && this.state.selection.id === id
        ? null
        : this.state.selection;
    this.emit({ ...this.state, animations, selection });
  }

  // ------------------------------------------------------------------- clip
  removeClip(animationId?: string): void {
    this.updateAnimation(animationId, (animation) =>
      this.markDirty({ ...animation, clip: null })
    );
  }

  updateClip(_id: string, patch: Partial<ArdyClip>, animationId?: string): void {
    this.updateAnimation(animationId, (animation) => {
      if (!animation.clip) return animation;
      const next: ArdyClip = { ...animation.clip, ...patch };
      next.sourceDurationFrames = Math.max(1, Math.round(next.sourceDurationFrames));
      next.trimInFrame = clamp(
        Math.round(next.trimInFrame),
        0,
        next.sourceDurationFrames - 1
      );
      next.trimOutFrame = clamp(
        Math.round(next.trimOutFrame),
        next.trimInFrame + 1,
        next.sourceDurationFrames
      );
      return { ...animation, clip: next };
    });
  }

  // --------------------------------------------------------------- playback
  setPlayhead(frame: number, fractional = false, animationId?: string): void {
    this.updateAnimation(
      animationId,
      (animation) => {
        const end = Math.max(
          this.state.fps * 10,
          animation.prompts.reduce((max, prompt) => Math.max(max, prompt.endFrame), 0) +
            Math.round(this.state.fps * 2)
        );
        const value = fractional ? frame : Math.round(frame);
        const next = clamp(value, 0, end);
        if (next === animation.playheadFrame) return animation;
        return { ...animation, playheadFrame: next };
      },
      false
    );
  }

  setPlaying(playing: boolean, animationId?: string): void {
    const targetId = animationId || this.state.activeAnimationId;
    if (!targetId) return;
    let changed = false;
    const animations = this.state.animations.map((animation) => {
      if (animation.id === targetId) {
        if (animation.playing === playing) return animation;
        changed = true;
        return { ...animation, playing };
      }
      if (playing && animation.playing) {
        changed = true;
        return { ...animation, playing: false };
      }
      return animation;
    });
    if (!changed) return;
    this.emit({ ...this.state, animations }, false);
  }

  togglePlaying(animationId?: string): void {
    const animation = animationId
      ? this.state.animations.find((item) => item.id === animationId)
      : this.activeAnimation;
    if (!animation) return;
    if (
      !animation.playing &&
      animation.playheadFrame >=
        Math.max(
          this.state.fps * 10,
          animation.prompts.reduce((max, prompt) => Math.max(max, prompt.endFrame), 0) +
            Math.round(this.state.fps * 2)
        ) -
          0.01
    ) {
      this.setPlayhead(0, false, animation.id);
    }
    this.setPlaying(!animation.playing, animation.id);
  }

  setZoom(zoom: number, animationId?: string): void {
    this.updateAnimation(animationId, (animation) => {
      const next = clamp(zoom, 0.15, 12);
      return next === animation.zoom ? animation : { ...animation, zoom: next };
    });
  }

  setPan(pan: number, animationId?: string): void {
    this.updateAnimation(animationId, (animation) => {
      const next = Math.max(0, pan);
      return next === animation.pan ? animation : { ...animation, pan: next };
    });
  }

  select(selection: ArdySelection): void {
    this.emit({ ...this.state, selection }, false);
  }

  clearSelection(): void {
    if (!this.state.selection) return;
    this.emit({ ...this.state, selection: null }, false);
  }

  // ------------------------------------------------------------ job / tab sync
  setEditorJob(jobId: string | null): void {
    if (this.state.editorJobId === jobId) return;
    this.emit({ ...this.state, editorJobId: jobId, jobProgress: null });
  }

  setJobProgress(progress: string | null): void {
    if (this.state.jobProgress === progress) return;
    this.emit({ ...this.state, jobProgress: progress }, false);
  }

  setViewResultForJobId(jobId: string | null): void {
    if (this.state.viewResultForJobId === jobId) return;
    this.emit({ ...this.state, viewResultForJobId: jobId }, false);
  }

  setFinalExportReady(ready: boolean): void {
    if (this.state.finalExportReady === ready) return;
    this.emit({ ...this.state, finalExportReady: ready }, false);
  }

  loadJobSession(
    targetPath: string,
    jobId: string,
    editorState: ArdyEditorState,
    fps?: number,
    finalExportReady = false
  ): void {
    if (this.state.targetPath && this.state.targetPath !== targetPath) {
      this.persistNow();
    }
    const animations: ArdyAnimation[] = (editorState.animations || []).map((animation) => ({
      id: animation.id,
      name: animation.name || "Animation",
      prompts: (animation.prompts || []).map((prompt, index) => ({
        id: prompt.id || uid("prompt"),
        startFrame: Number(prompt.startFrame) || 0,
        endFrame: Number(prompt.endFrame) || 150,
        text: String(prompt.text || ""),
        color: prompt.color || promptColor(index),
      })),
      constraints: Array.isArray(animation.constraints) ? animation.constraints : [],
      clip: null,
      playheadFrame: 0,
      zoom: 1.15,
      pan: 0,
      playing: false,
      status: "draft" as AnimationStatus,
      dirty: false,
      error: null,
      pendingVariationSeq: null,
    }));
    const activeId =
      editorState.activeAnimationId &&
      animations.some((item) => item.id === editorState.activeAnimationId)
        ? editorState.activeAnimationId
        : animations[0]?.id || null;
    const next: ArdySnapshot = {
      ...emptySnapshot(),
      targetPath,
      editorOpen: true,
      fps: Number(editorState.fps) || Number(fps) || this.state.fps || 30,
      animations,
      activeAnimationId: activeId,
      editorJobId: jobId,
      viewResultForJobId: null,
      finalExportReady,
    };
    this.emit(next, true);
  }

  queueVariation(animationId: string, seq: number, jobId: string): void {
    const animations = this.state.animations.map((animation) =>
      animation.id === animationId
        ? {
            ...animation,
            pendingVariationSeq: seq,
            status: "queued" as AnimationStatus,
            error: null,
            playing: false,
          }
        : animation
    );
    this.emit({ ...this.state, animations, editorJobId: jobId });
  }

  applyVariationStatus(
    animationId: string,
    seq: number,
    status: AnimationStatus,
    error?: string | null
  ): void {
    const animations = this.state.animations.map((animation): ArdyAnimation => {
      if (animation.id !== animationId) return animation;
      if (
        animation.pendingVariationSeq !== null &&
        animation.pendingVariationSeq !== undefined &&
        seq < animation.pendingVariationSeq
      ) {
        return animation;
      }
      if (status === "queued") {
        return { ...animation, status: "queued", error: null };
      }
      if (status === "generating") {
        return { ...animation, status: "generating", error: null };
      }
      if (status === "ready") {
        return {
          ...animation,
          status: "ready",
          pendingVariationSeq: null,
          dirty: false,
          error: null,
        };
      }
      if (status === "error" || status === "canceled") {
        return {
          ...animation,
          status: status as AnimationStatus,
          error: error || (status === "canceled" ? "Canceled" : "Generation failed"),
          pendingVariationSeq: null,
          dirty: true,
        };
      }
      return animation;
    });
    this.emit({ ...this.state, animations });
  }

  completeVariation(animationId: string, seq: number, info: GeneratedClipInfo): void {
    const animations = this.state.animations.map((animation) => {
      if (animation.id !== animationId) return animation;
      const previous = animation.clip;
      if (previous && previous.variationId > seq) return animation;
      const clip: ArdyClip = {
        variationId: seq,
        jobId: info.jobId,
        artifactUrl: info.artifactUrl,
        artifactPath: info.artifactPath || null,
        actionName: info.actionName,
        gltfAnimation: info.gltfAnimation || null,
        sourceIndex: info.sourceIndex ?? 0,
        npzPath: info.npzPath || null,
        sourceDurationFrames: Math.max(1, info.sourceDurationFrames),
        fps: info.fps || this.state.fps,
        trimInFrame: previous && previous.variationId === seq ? previous.trimInFrame : 0,
        trimOutFrame: previous && previous.variationId === seq ? previous.trimOutFrame : Math.max(1, info.sourceDurationFrames),
      };
      const hasNewer =
        animation.pendingVariationSeq !== null &&
        animation.pendingVariationSeq !== undefined &&
        animation.pendingVariationSeq > seq;
      return {
        ...animation,
        clip,
        status: hasNewer ? animation.status : ("ready" as AnimationStatus),
        dirty: hasNewer ? animation.dirty : false,
        error: hasNewer ? animation.error : null,
        pendingVariationSeq: hasNewer ? animation.pendingVariationSeq : null,
        playheadFrame:
          animation.playheadFrame > 0 || !hasNewer ? animation.playheadFrame : 0,
      };
    });
    this.emit({ ...this.state, animations });
  }

  defaultFpsForModel(model: string | null | undefined): number {
    return modelFps(model);
  }
}

export const ardyStore = new ArdyStore();
