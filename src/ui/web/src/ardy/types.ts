export type ArdyTrack =
  | "root2d"
  | "fullbody"
  | "left-hand"
  | "right-hand"
  | "left-foot"
  | "right-foot";

export type AnimationStatus =
  | "draft"
  | "dirty"
  | "queued"
  | "generating"
  | "ready"
  | "error"
  | "canceled";

export interface ArdyPrompt {
  id: string;
  startFrame: number;
  endFrame: number;
  text: string;
  color: string;
}

export type ArdyVec3 = [number, number, number];
export type ArdyQuat = [number, number, number, number];

export interface ArdyConstraint {
  id: string;
  track: ArdyTrack;
  kind: "keyframe" | "interval";
  startFrame: number;
  endFrame?: number;
  x: number;
  z: number;
  heading: number;
  endX?: number;
  endZ?: number;
  endHeading?: number;
  dense?: boolean;
  clipId?: string | null;
  clipFrame?: number;
  /** Absolute model-local target position (Y-up) for pose constraints. */
  position?: ArdyVec3;
  /** World-space rotation delta relative to the captured pose. */
  rotation?: ArdyQuat;
}

export interface ArdyGroundAlignment {
  enabled: boolean;
  offsetY: number;
}

export interface ArdyGeneratedSnapshot {
  prompts: ArdyPrompt[];
  constraints: ArdyConstraint[];
  inPlace: boolean;
}

export interface ArdyClip {
  variationId: number;
  jobId: string;
  artifactUrl: string;
  artifactPath?: string | null;
  actionName: string;
  gltfAnimation?: string | null;
  sourceIndex?: number;
  npzPath?: string | null;
  sourceDurationFrames: number;
  fps: number;
  trimInFrame: number;
  trimOutFrame: number;
  boneMap?: Record<string, string>;
}

export interface ArdyAnimation {
  id: string;
  name: string;
  prompts: ArdyPrompt[];
  constraints: ArdyConstraint[];
  clip: ArdyClip | null;
  inPlace: boolean;
  playheadFrame: number;
  zoom: number;
  pan: number;
  playing: boolean;
  status: AnimationStatus;
  dirty: boolean;
  error?: string | null;
  pendingVariationSeq?: number | null;
  generated?: ArdyGeneratedSnapshot | null;
  pendingSnapshot?: ArdyGeneratedSnapshot | null;
}

export type ArdySelection =
  | { kind: "prompt"; id: string }
  | { kind: "clip"; id: string }
  | { kind: "constraint"; id: string; handle?: "start" | "end" }
  | null;

export interface ArdySnapshot {
  targetPath: string | null;
  editorOpen: boolean;
  fps: number;
  animations: ArdyAnimation[];
  activeAnimationId: string | null;
  maxPromptSeconds: number;
  selection: ArdySelection;
  groundAlignment: ArdyGroundAlignment;
  editorJobId: string | null;
  jobProgress: string | null;
  viewResultForJobId: string | null;
  viewMode: "editor" | "preview";
  hydrated: boolean;
}

export interface ArdyEditorAnimationState {
  id: string;
  name: string;
  prompts: ArdyPrompt[];
  constraints: ArdyConstraint[];
  clip?: ArdyClip | null;
  inPlace?: boolean;
  status?: AnimationStatus;
  dirty?: boolean;
  error?: string | null;
  pendingVariationSeq?: number | null;
  generated?: ArdyGeneratedSnapshot | null;
  pendingSnapshot?: ArdyGeneratedSnapshot | null;
  playheadFrame?: number;
  zoom?: number;
  pan?: number;
}

export interface ArdyEditorState {
  version?: number;
  activeAnimationId?: string | null;
  fps?: number;
  animations: ArdyEditorAnimationState[];
  groundAlignment?: Partial<ArdyGroundAlignment>;
}

export interface ArdyJobVariation {
  seq: number;
  kind: string;
  animation_id?: string | null;
  requested?: string[];
  status: string;
  error?: string | null;
  created?: string | null;
  started?: string | null;
  finished?: string | null;
  progress?: unknown;
  returncode?: number | null;
}

export interface GeneratedClipInfo {
  animationId: string;
  variationId: number;
  jobId: string;
  artifactUrl: string;
  artifactPath?: string | null;
  actionName: string;
  gltfAnimation?: string | null;
  sourceIndex?: number;
  npzPath?: string | null;
  sourceDurationFrames: number;
  fps: number;
  boneMap?: Record<string, string>;
}

export const ARDY_TRACKS: { id: ArdyTrack; label: string; color: string }[] = [
  { id: "root2d", label: "2D Root", color: "#c084fc" },
  { id: "fullbody", label: "Full Body", color: "#f59e0b" },
  { id: "left-hand", label: "Left Hand", color: "#34d399" },
  { id: "right-hand", label: "Right Hand", color: "#f472b6" },
  { id: "left-foot", label: "Left Foot", color: "#60a5fa" },
  { id: "right-foot", label: "Right Foot", color: "#fb923c" },
];

export const PROMPT_COLORS = [
  "#2f9e44",
  "#9c36b5",
  "#e67700",
  "#1971c2",
  "#0c8599",
  "#d9480f",
  "#ae3ec9",
  "#37b24d",
];

export function promptColor(index: number): string {
  return PROMPT_COLORS[index % PROMPT_COLORS.length];
}

export function modelFps(model: string | null | undefined): number {
  const key = String(model || "").toLowerCase();
  if (key.startsWith("core")) return 20;
  if (key.startsWith("g1")) return 25;
  return 30;
}

export function trackMeta(track: ArdyTrack) {
  return ARDY_TRACKS.find((item) => item.id === track) || ARDY_TRACKS[0];
}

export function clipDisplayFrames(clip: ArdyClip): number {
  return Math.max(1, clip.trimOutFrame - clip.trimInFrame);
}

export function animationBusy(animation: ArdyAnimation | null | undefined): boolean {
  if (!animation) return false;
  return (
    animation.status === "queued" ||
    animation.status === "generating" ||
    animation.pendingVariationSeq !== null &&
      animation.pendingVariationSeq !== undefined &&
      animation.status !== "error" &&
      animation.status !== "canceled" &&
      animation.status !== "ready" &&
      animation.status !== "draft" &&
      animation.status !== "dirty"
  );
}
