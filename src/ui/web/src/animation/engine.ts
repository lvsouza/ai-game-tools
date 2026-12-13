import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { FBXLoader } from "three/examples/jsm/loaders/FBXLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { clone as cloneSkeleton } from "three/examples/jsm/utils/SkeletonUtils.js";

/**
 * Motor de animação do estúdio (client-side).
 *
 * Carrega um modelo-alvo rigado e um modelo-fonte com clipes, correlaciona os
 * ossos (auto por nome + manual) e aplica o retarget. Mantém uma cena própria
 * para o viewport (clone do alvo + mixer) e exporta um GLB combinado.
 */

export type RetargetMode = "retarget" | "simple";

export interface LoadedModel {
  root: THREE.Object3D;
  animations: THREE.AnimationClip[];
  bones: THREE.Bone[];
  restQuat: Map<string, THREE.Quaternion>;
  restPos: Map<string, THREE.Vector3>;
  rootBone: string | null;
}

export interface ClipInfo {
  key: string;
  name: string;
  duration: number;
  origin: "source" | "target";
  selected: boolean;
}

export interface AnimationState {
  version: number;
  status: "idle" | "loading" | "ready" | "error";
  message: string | null;
  error: string | null;
  targetUrl: string | null;
  sourceUrl: string | null;
  targetName: string | null;
  sourceName: string | null;
  sourceKind: "upload" | "catalog" | null;
  sourceRig: string | null;
  catalogKey: string | null;
  targetBones: string[];
  sourceBones: string[];
  sourceMoments: string[];
  mapping: Record<string, string>;
  clips: ClipInfo[];
  selectedClips: string[];
  activeClip: string | null;
  mode: RetargetMode;
  rootMotion: boolean;
  duration: number;
  previewVersion: number;
}

const NOISE_TOKENS = new Set([
  "bone", "bones", "jnt", "joint", "joints", "def", "deform", "org", "mch",
  "ctrl", "bn", "armature", "b", "j", "skin", "rig", "end", "tip", "leaf",
]);

const COMPOUND_TOKENS: Record<string, string[]> = {
  upperarm: ["upper", "arm"],
  lowerarm: ["lower", "arm"],
  forearm: ["fore", "arm"],
  upperleg: ["upper", "leg"],
  lowerleg: ["lower", "leg"],
  upleg: ["up", "leg"],
  loleg: ["lo", "leg"],
  upperchest: ["upper", "chest"],
  clavicle: ["shoulder"],
};

function tokenize(name: string): string[] {
  const segment = name.split(/[|:]/).pop() || name;
  const spaced = segment
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
    .replace(/([A-Za-z])(\d)/g, "$1 $2")
    .replace(/(\d)([A-Za-z])/g, "$1 $2")
    .toLowerCase();
  const raw = spaced.split(/[^a-z0-9]+/).filter(Boolean);
  const tokens: string[] = [];
  for (const token of raw) {
    const compound = COMPOUND_TOKENS[token];
    if (compound) tokens.push(...compound);
    else if (!NOISE_TOKENS.has(token)) tokens.push(token);
  }
  return tokens;
}

/** Ossos terminadores (leaf/tip) não devem competir com o osso real no auto-map. */
function isLeafBone(name: string): boolean {
  return /(^|[^a-z])(leaf|tip|nub|end)([^a-z]|$)/i.test(name);
}

/** Categoria semântica aproximada de um osso (para auto-mapeamento). */
export function slotForBone(name: string): string | null {
  const tokens = tokenize(name);
  if (tokens.length === 0) return null;
  const has = (...values: string[]) => values.some((value) => tokens.includes(value));
  const numbers = tokens
    .filter((token) => /^\d+$/.test(token))
    .map((token) => Number.parseInt(token, 10));
  const side = has("left", "l", "lf", "lft")
    ? "left"
    : has("right", "r", "rt", "rgt")
      ? "right"
      : "";

  if (has("hips", "hip", "pelvis")) return "hips";
  if (has("neck")) return "neck";
  if (has("head")) return "head";
  if (has("spine")) {
    const index = numbers[0];
    if (index === 3) return "spine3";
    if (index === 2) return "spine2";
    if (index === 1) return "spine1";
    return "spine";
  }
  if (has("chest")) return has("upper") ? "spine3" : "spine2";

  if (!side) return null;
  if (has("shoulder")) return `${side}_shoulder`;
  if (has("upper") && has("arm")) return `${side}_upperarm`;
  if ((has("fore", "lower", "lo")) && has("arm")) return `${side}_forearm`;
  if (has("hand") && !has("thumb", "index", "middle", "ring", "pinky", "finger")) {
    return `${side}_hand`;
  }
  if (has("thigh")) return `${side}_upleg`;
  if (has("calf", "shin")) return `${side}_leg`;
  if (has("ball")) return `${side}_toe`;
  if ((has("upper", "up")) && has("leg")) return `${side}_upleg`;
  if ((has("lower", "lo")) && has("leg")) return `${side}_leg`;
  if (has("foot")) return `${side}_foot`;
  if (has("toe")) return `${side}_toe`;
  if (has("arm")) return `${side}_upperarm`;
  if (has("leg")) return `${side}_leg`;
  return null;
}

/** Sugere mapeamento source→target por categoria semântica dos nomes. */
export function autoMapBones(
  sourceBones: string[],
  targetBones: string[],
  base: Record<string, string> = {}
): Record<string, string> {
  const targetBySlot = new Map<string, string>();
  for (const bone of targetBones) {
    const slot = slotForBone(bone);
    if (slot && !targetBySlot.has(slot)) targetBySlot.set(slot, bone);
  }
  const mapping: Record<string, string> = { ...base };
  for (const bone of sourceBones) {
    if (isLeafBone(bone)) continue;
    const slot = slotForBone(bone);
    if (!slot) continue;
    const target = targetBySlot.get(slot);
    if (target && !mapping[bone]) mapping[bone] = target;
  }
  return mapping;
}

function splitTrackName(trackName: string): { node: string; property: string } {
  const dot = trackName.lastIndexOf(".");
  if (dot <= 0) return { node: trackName, property: "" };
  return { node: trackName.slice(0, dot), property: trackName.slice(dot + 1) };
}

async function loadModel(url: string, filename: string): Promise<LoadedModel> {
  const lower = filename.toLowerCase();
  let root: THREE.Object3D;
  let animations: THREE.AnimationClip[] = [];
  if (lower.endsWith(".fbx")) {
    const fbx = await new FBXLoader().loadAsync(url);
    root = fbx;
    animations = fbx.animations || [];
  } else {
    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    const gltf = await loader.loadAsync(url);
    root = gltf.scene;
    animations = gltf.animations || [];
  }

  const bones: THREE.Bone[] = [];
  root.traverse((object) => {
    const bone = object as THREE.Bone;
    if (bone.isBone) bones.push(bone);
  });
  const restQuat = new Map<string, THREE.Quaternion>();
  const restPos = new Map<string, THREE.Vector3>();
  for (const bone of bones) {
    restQuat.set(bone.name, bone.quaternion.clone());
    restPos.set(bone.name, bone.position.clone());
  }
  const rootBone =
    bones.find((bone) => !bone.parent || !(bone.parent as THREE.Bone).isBone)?.name ??
    bones[0]?.name ??
    null;

  return { root, animations, bones, restQuat, restPos, rootBone };
}

function quaternionTrack(
  track: THREE.KeyframeTrack,
  outName: string,
  sourceRest: THREE.Quaternion | undefined,
  targetRest: THREE.Quaternion | undefined,
  mode: RetargetMode
): THREE.KeyframeTrack | null {
  const values = track.values;
  const out = new Float32Array(values.length);
  const src = new THREE.Quaternion();
  const delta = new THREE.Quaternion();
  const result = new THREE.Quaternion();
  for (let i = 0; i < values.length; i += 4) {
    src.set(values[i], values[i + 1], values[i + 2], values[i + 3]);
    if (mode === "retarget" && sourceRest && targetRest) {
      delta.copy(sourceRest).invert().multiply(src);
      result.copy(targetRest).multiply(delta);
    } else {
      result.copy(src);
    }
    out[i] = result.x;
    out[i + 1] = result.y;
    out[i + 2] = result.z;
    out[i + 3] = result.w;
  }
  return new THREE.QuaternionKeyframeTrack(outName, Array.from(track.times), out);
}

function positionTrack(
  track: THREE.KeyframeTrack,
  outName: string,
  sourceRest: THREE.Vector3 | undefined,
  targetRest: THREE.Vector3 | undefined
): THREE.KeyframeTrack | null {
  const values = track.values;
  const out = new Float32Array(values.length);
  const sx = sourceRest?.x ?? 0;
  const sy = sourceRest?.y ?? 0;
  const sz = sourceRest?.z ?? 0;
  const tx = targetRest?.x ?? 0;
  const ty = targetRest?.y ?? 0;
  const tz = targetRest?.z ?? 0;
  for (let i = 0; i < values.length; i += 3) {
    out[i] = tx + (values[i] - sx);
    out[i + 1] = ty + (values[i + 1] - sy);
    out[i + 2] = tz + (values[i + 2] - sz);
  }
  return new THREE.VectorKeyframeTrack(outName, Array.from(track.times), out);
}

const initialState: AnimationState = {
  version: 0,
  status: "idle",
  message: null,
  error: null,
  targetUrl: null,
  sourceUrl: null,
  targetName: null,
  sourceName: null,
  sourceKind: null,
  sourceRig: null,
  catalogKey: null,
  targetBones: [],
  sourceBones: [],
  sourceMoments: [],
  mapping: {},
  clips: [],
  selectedClips: [],
  activeClip: null,
  mode: "retarget",
  rootMotion: true,
  duration: 0,
  previewVersion: 0,
};

class AnimationEngine {
  state: AnimationState = initialState;
  readonly scene = new THREE.Scene();
  previewRoot: THREE.Object3D | null = null;
  mixer: THREE.AnimationMixer | null = null;
  playing = false;

  private listeners = new Set<() => void>();
  private targetModel: LoadedModel | null = null;
  private sourceModel: LoadedModel | null = null;
  private clipByKey = new Map<string, THREE.AnimationClip>();
  private targetSeq = 0;
  private sourceSeq = 0;

  constructor() {
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const key = new THREE.DirectionalLight(0xffffff, 2.1);
    key.position.set(3, 5, 2);
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x7c6cff, 0.8);
    rim.position.set(-4, 2, -3);
    this.scene.add(rim);
    const grid = new THREE.GridHelper(10, 20, 0x2a3142, 0x171d2a);
    grid.position.y = -0.001;
    this.scene.add(grid);
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  getState = (): AnimationState => this.state;

  private emit() {
    this.state = { ...this.state, version: this.state.version + 1 };
    for (const listener of this.listeners) listener();
  }

  private patch(patch: Partial<AnimationState>) {
    this.state = { ...this.state, ...patch };
    this.emit();
  }

  getCurrentTime(): number {
    return this.mixer ? this.mixer.time : 0;
  }

  getDuration(): number {
    return this.state.duration;
  }

  setTime(time: number) {
    if (this.mixer) this.mixer.setTime(Math.max(0, time));
  }

  play() {
    this.playing = true;
  }

  pause() {
    this.playing = false;
  }

  togglePlay() {
    this.playing = !this.playing;
  }

  update(delta: number) {
    if (this.playing && this.mixer) {
      this.mixer.update(delta);
      const duration = this.state.duration;
      if (duration > 0 && this.mixer.time > duration) {
        this.mixer.setTime(0);
      }
    }
  }

  async loadTarget(url: string, filename: string) {
    const seq = ++this.targetSeq;
    this.patch({ status: "loading", message: `Carregando rig: ${filename}…`, error: null });
    try {
      const model = await loadModel(url, filename);
      if (seq !== this.targetSeq) return;
      this.targetModel = model;
      this.patch({
        targetUrl: url,
        targetName: filename,
        targetBones: model.bones.map((bone) => bone.name),
      });
      // Preserva clipes já existentes no modelo (ex.: "adicionar mais animações").
      const targetClipKeys = model.animations.map((clip) => `target:${clip.name}`);
      if (targetClipKeys.length > 0) {
        this.patch({
          selectedClips: Array.from(new Set([...this.state.selectedClips, ...targetClipKeys])),
          activeClip: this.state.activeClip || targetClipKeys[0],
        });
      }
      if (this.sourceModel) {
        const sourceBones = this.sourceModel.bones.map((bone) => bone.name);
        const targetBones = model.bones.map((bone) => bone.name);
        const base =
          Object.keys(this.state.mapping).length === 0
            ? autoMapBones(sourceBones, targetBones, this.state.mapping)
            : this.state.mapping;
        const mapping = this.withRootMapping(base, this.sourceModel, model);
        if (mapping !== this.state.mapping) this.patch({ mapping });
      }
      this.rebuild();
      this.patch({ status: "ready", message: null });
    } catch (error) {
      this.patch({
        status: "error",
        message: null,
        error: `Falha ao carregar o rig: ${error instanceof Error ? error.message : error}`,
      });
    }
  }

  async loadSource(
    url: string,
    filename: string,
    meta: { kind?: "upload" | "catalog"; rig?: string | null; key?: string | null } = {}
  ) {
    const seq = ++this.sourceSeq;
    this.patch({ status: "loading", message: `Carregando animação: ${filename}…`, error: null });
    try {
      const model = await loadModel(url, filename);
      if (seq !== this.sourceSeq) return;
      this.sourceModel = model;
      const sourceBones = model.bones.map((bone) => bone.name);
      const mapping = this.withRootMapping(
        autoMapBones(sourceBones, this.state.targetBones),
        model,
        this.targetModel
      );
      const sourceClips = model.animations.map((clip) => `source:${clip.name}`);
      // Seleciona só o primeiro clipe por padrão; o usuário escolhe os demais.
      const preselected = sourceClips.slice(0, 1);
      const selected = Array.from(new Set([...this.state.selectedClips, ...preselected]));
      this.patch({
        sourceUrl: url,
        sourceName: filename,
        sourceKind: meta.kind ?? "upload",
        sourceRig: meta.rig ?? null,
        catalogKey: meta.key ?? null,
        sourceBones,
        sourceMoments: model.animations.map((clip) => clip.name),
        mapping,
        selectedClips: selected,
        activeClip: this.state.activeClip || sourceClips[0] || null,
      });
      this.rebuild();
      this.patch({ status: "ready", message: null });
    } catch (error) {
      this.patch({
        status: "error",
        message: null,
        error: `Falha ao carregar a animação: ${error instanceof Error ? error.message : error}`,
      });
    }
  }

  /** Carrega um clipe do catálogo estático (Mesh2Motion) como fonte. */
  async loadCatalogClip(clip: { id: string; name: string; rig: string; url: string }) {
    await this.loadSource(clip.url, clip.name, {
      kind: "catalog",
      rig: clip.rig,
      key: clip.id,
    });
  }

  clearTarget() {
    this.targetModel = null;
    this.patch({
      targetUrl: null,
      targetName: null,
      targetBones: [],
      clips: [],
      duration: 0,
      activeClip: null,
    });
    this.disposePreview();
  }

  clearSource() {
    this.sourceModel = null;
    this.patch({
      sourceUrl: null,
      sourceName: null,
      sourceKind: null,
      sourceRig: null,
      catalogKey: null,
      sourceBones: [],
      sourceMoments: [],
      mapping: {},
      selectedClips: this.state.selectedClips.filter((key) => key.startsWith("target:")),
    });
    this.rebuild();
  }

  setMapping(sourceBone: string, targetBone: string) {
    const mapping = { ...this.state.mapping };
    if (targetBone) mapping[sourceBone] = targetBone;
    else delete mapping[sourceBone];
    this.patch({ mapping });
    this.rebuild();
  }

  private withRootMapping(
    mapping: Record<string, string>,
    source: LoadedModel | null,
    target: LoadedModel | null
  ): Record<string, string> {
    if (!source || !target || !this.state.rootMotion) return mapping;
    const sourceRoot = source.rootBone;
    const targetRoot = target.rootBone;
    if (!sourceRoot || !targetRoot) return mapping;
    if (mapping[sourceRoot]) return mapping;
    if (Object.values(mapping).includes(targetRoot)) return mapping;
    return { ...mapping, [sourceRoot]: targetRoot };
  }

  applyAutoMap() {
    const mapping = this.withRootMapping(
      autoMapBones(this.state.sourceBones, this.state.targetBones),
      this.sourceModel,
      this.targetModel
    );
    this.patch({ mapping });
    this.rebuild();
  }

  setMappingPreset(mapping: Record<string, string>) {
    this.patch({ mapping: { ...mapping } });
    this.rebuild();
  }

  setMode(mode: RetargetMode) {
    this.patch({ mode });
    this.rebuild();
  }

  setRootMotion(rootMotion: boolean) {
    this.patch({ rootMotion });
    this.rebuild();
  }

  toggleClip(key: string) {
    const selected = new Set(this.state.selectedClips);
    if (selected.has(key)) selected.delete(key);
    else selected.add(key);
    const next = Array.from(selected);
    const active = this.state.activeClip && selected.has(this.state.activeClip)
      ? this.state.activeClip
      : next[0] || null;
    this.patch({ selectedClips: next, activeClip: active });
    this.rebuild();
  }

  setActiveClip(key: string) {
    this.patch({ activeClip: key });
    this.rebuildMixer();
  }

  private allClips(): { key: string; clip: THREE.AnimationClip; origin: "source" | "target" }[] {
    const result: { key: string; clip: THREE.AnimationClip; origin: "source" | "target" }[] = [];
    if (this.sourceModel) {
      for (const clip of this.sourceModel.animations) {
        result.push({ key: `source:${clip.name}`, clip, origin: "source" });
      }
    }
    if (this.targetModel) {
      for (const clip of this.targetModel.animations) {
        result.push({ key: `target:${clip.name}`, clip, origin: "target" });
      }
    }
    return result;
  }

  private retargetClip(sourceClip: THREE.AnimationClip): THREE.AnimationClip {
    if (!this.sourceModel || !this.targetModel) return sourceClip;
    const tracks: THREE.KeyframeTrack[] = [];
    const used = new Set<string>();
    for (const track of sourceClip.tracks) {
      const { node, property } = splitTrackName(track.name);
      const targetBone = this.state.mapping[node];
      if (!targetBone) continue;
      const key = `${targetBone}.${property}`;
      if (used.has(key)) continue;
      const sourceRestQ = this.sourceModel.restQuat.get(node);
      const targetRestQ = this.targetModel.restQuat.get(targetBone);
      if (property === "quaternion") {
        const converted = quaternionTrack(
          track,
          `${targetBone}.quaternion`,
          sourceRestQ,
          targetRestQ,
          this.state.mode
        );
        if (converted) {
          tracks.push(converted);
          used.add(key);
        }
      } else if (property === "position") {
        if (!this.state.rootMotion) continue;
        if (node !== this.sourceModel.rootBone) continue;
        const converted = positionTrack(
          track,
          `${targetBone}.position`,
          this.sourceModel.restPos.get(node),
          this.targetModel.restPos.get(targetBone)
        );
        if (converted) {
          tracks.push(converted);
          used.add(key);
        }
      }
    }
    return new THREE.AnimationClip(sourceClip.name, sourceClip.duration, tracks);
  }

  private rebuildClips() {
    this.clipByKey.clear();
    const selected = new Set(this.state.selectedClips);
    for (const entry of this.allClips()) {
      if (!selected.has(entry.key)) continue;
      const clip =
        entry.origin === "source" ? this.retargetClip(entry.clip) : entry.clip.clone();
      if (clip.tracks.length === 0) continue;
      this.clipByKey.set(entry.key, clip);
    }
    const clips = this.allClips().map((entry) => ({
      key: entry.key,
      name: entry.clip.name,
      duration: entry.clip.duration,
      origin: entry.origin,
      selected: selected.has(entry.key),
    }));
    const active = this.state.activeClip;
    const activeClip = active && this.clipByKey.has(active)
      ? active
      : this.clipByKey.keys().next().value ?? null;
    this.patch({ clips, activeClip });
  }

  private rebuildMixer() {
    if (!this.previewRoot) return;
    if (this.mixer) {
      this.mixer.stopAllAction();
      this.mixer.uncacheRoot(this.previewRoot);
    }
    this.mixer = new THREE.AnimationMixer(this.previewRoot);
    const activeKey = this.state.activeClip;
    const clip = activeKey ? this.clipByKey.get(activeKey) : undefined;
    if (clip) {
      const action = this.mixer.clipAction(clip);
      action.setLoop(THREE.LoopRepeat, Infinity);
      action.play();
      this.mixer.setTime(0);
      this.patch({ duration: clip.duration });
    } else {
      this.patch({ duration: 0 });
    }
    this.playing = !!clip;
  }

  private disposePreview() {
    if (this.mixer && this.previewRoot) {
      this.mixer.stopAllAction();
      this.mixer.uncacheRoot(this.previewRoot);
    }
    this.mixer = null;
    if (this.previewRoot) {
      this.scene.remove(this.previewRoot);
      this.previewRoot = null;
    }
  }

  private rebuild() {
    this.rebuildClips();
    if (!this.targetModel) {
      this.disposePreview();
      this.emit();
      return;
    }
    this.disposePreview();
    const preview = cloneSkeleton(this.targetModel.root) as THREE.Object3D;
    this.scene.add(preview);
    this.previewRoot = preview;
    this.patch({ previewVersion: this.state.previewVersion + 1 });
    this.rebuildMixer();
  }

  async exportGlb(): Promise<Blob> {
    if (!this.targetModel) throw new Error("carregue um modelo rigado primeiro");
    if (this.clipByKey.size === 0) {
      throw new Error("selecione ao menos uma animação com ossos mapeados");
    }
    const clone = cloneSkeleton(this.targetModel.root) as THREE.Object3D;
    const animations = Array.from(this.clipByKey.values()).map((clip) => clip.clone());
    const exporter = new GLTFExporter();
    const result = await exporter.parseAsync(clone, {
      binary: true,
      onlyVisible: false,
      animations,
    });
    if (!(result instanceof ArrayBuffer)) {
      throw new Error("exportador não retornou binário GLB");
    }
    return new Blob([result], { type: "model/gltf-binary" });
  }
}

export const animationEngine = new AnimationEngine();
