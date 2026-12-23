import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { FBXLoader } from "three/examples/jsm/loaders/FBXLoader.js";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { loadCatalog, type CatalogClip } from "../animation/catalog";
import { loadRigPresets, applyHandVariant, type HandVariant, type RigPreset } from "./presets";
import SkinningAlgorithm from "./skinning/SkinningAlgorithm";
import { WeightPaintManager } from "./weight-painting/WeightPaintManager";
import { WeightPaintBrush } from "./weight-painting/WeightPaintBrush";
import { generateDeterministicBoneColors } from "./weight-painting/colors";
import { type WeightPaintMode } from "./weight-painting/interfaces/WeightPaintMode";
import { IndependentBoneMovement } from "./IndependentBoneMovement";
import { readStoredLocale, translate } from "../i18n";
import { calculateBoneBaseName, isLeafBone } from "./skinning/Utilities";

const t = (key: string, params?: Record<string, string | number>) =>
  translate(readStoredLocale() ?? "en", key, params);

export type RigStep = "model" | "preset" | "joints" | "weights" | "test";
export type RigEditMode = "drag" | "gizmo" | "model";

export interface RigBoneInfo {
  name: string;
  parent: string | null;
  depth: number;
  leaf: boolean;
}

export interface RigState {
  version: number;
  status: "idle" | "loading" | "ready" | "error";
  message: string | null;
  error: string | null;
  step: RigStep;
  presets: RigPreset[];
  modelLoaded: boolean;
  modelName: string | null;
  presetId: string | null;
  handType: HandVariant;
  skeletonLoaded: boolean;
  skeletonScale: number;
  bones: RigBoneInfo[];
  selectedBone: string | null;
  mirrorMode: boolean;
  independentMovement: boolean;
  editMode: RigEditMode;
  undoCount: number;
  redoCount: number;
  skinReady: boolean;
  skinDirty: boolean;
  skinning: boolean;
  skinProgress: number;
  headCorrection: boolean;
  headPlaneHeight: number;
  weightPaintEnabled: boolean;
  weightPaintBone: string | null;
  weightPaintMode: WeightPaintMode;
  weightBrushRadius: number;
  weightBrushStrength: number;
  weightMirror: boolean;
  weightUndoCount: number;
  weightRedoCount: number;
  weightPaintedCount: number;
  weightPreview: boolean;
  clips: CatalogClip[];
  previewClipId: string | null;
  selectedClipIds: string[];
  exporting: boolean;
  frameVersion: number;
}

interface BoneTransform {
  position: THREE.Vector3;
  quaternion: THREE.Quaternion;
  scale: THREE.Vector3;
}

type BoneSnapshot = Map<string, BoneTransform>;

interface RigSnapshot {
  bones: BoneSnapshot;
  skeleton: BoneTransform;
  model: BoneTransform;
  skeletonScale: number;
}

function captureObjectTransform(object: THREE.Object3D): BoneTransform {
  return {
    position: object.position.clone(),
    quaternion: object.quaternion.clone(),
    scale: object.scale.clone(),
  };
}

function applyObjectTransform(object: THREE.Object3D, value: BoneTransform): void {
  object.position.copy(value.position);
  object.quaternion.copy(value.quaternion);
  object.scale.copy(value.scale);
}

const initialState: RigState = {
  version: 0,
  status: "idle",
  message: null,
  error: null,
  step: "model",
  presets: [],
  modelLoaded: false,
  modelName: null,
  presetId: null,
  handType: "all-fingers",
  skeletonLoaded: false,
  skeletonScale: 1,
  bones: [],
  selectedBone: null,
  mirrorMode: true,
  independentMovement: false,
  editMode: "drag",
  undoCount: 0,
  redoCount: 0,
  skinReady: false,
  skinDirty: false,
  skinning: false,
  skinProgress: 0,
  headCorrection: false,
  headPlaneHeight: 1.4,
  weightPaintEnabled: false,
  weightPaintBone: null,
  weightPaintMode: "add",
  weightBrushRadius: 24,
  weightBrushStrength: 0.5,
  weightMirror: true,
  weightUndoCount: 0,
  weightRedoCount: 0,
  weightPaintedCount: 0,
  weightPreview: true,
  clips: [],
  previewClipId: null,
  selectedClipIds: [],
  exporting: false,
  frameVersion: 0,
};

function snapshotBones(bones: THREE.Bone[]): BoneSnapshot {
  const snapshot: BoneSnapshot = new Map();
  for (const bone of bones) {
    snapshot.set(bone.uuid, {
      position: bone.position.clone(),
      quaternion: bone.quaternion.clone(),
      scale: bone.scale.clone(),
    });
  }
  return snapshot;
}

function restoreBones(bones: THREE.Bone[], snapshot: BoneSnapshot): void {
  for (const bone of bones) {
    const value = snapshot.get(bone.uuid);
    if (!value) continue;
    bone.position.copy(value.position);
    bone.quaternion.copy(value.quaternion);
    bone.scale.copy(value.scale);
  }
}

export class ManualRigEngine {
  readonly scene = new THREE.Scene();
  readonly modelGroup = new THREE.Group();
  readonly skeletonGroup = new THREE.Group();
  readonly skinnedGroup = new THREE.Group();

  state: RigState = { ...initialState };
  bones: THREE.Bone[] = [];
  modelMeshes: THREE.Mesh[] = [];
  skinnedMeshes: THREE.SkinnedMesh[] = [];
  skeleton: THREE.Skeleton | null = null;

  private listeners = new Set<() => void>();
  private baseTransforms = new Map<string, BoneTransform>();
  private undoStack: RigSnapshot[] = [];
  private redoStack: RigSnapshot[] = [];
  private previewSnapshot: BoneSnapshot | null = null;
  private positionBoneName: string | null = null;
  private lastScaleUndoAt = 0;
  private independent = new IndependentBoneMovement();
  private dragBone: THREE.Bone | null = null;
  private dragMirrorBone: THREE.Bone | undefined;
  private skeletonHelper: THREE.SkeletonHelper | null = null;
  private jointPoints: THREE.Points | null = null;
  private selectedMarker: THREE.Mesh | null = null;
  private brushRing: THREE.Mesh | null = null;
  private previewMaterial = new THREE.MeshBasicMaterial({
    vertexColors: true,
    side: THREE.DoubleSide,
  });
  private weightPaintManager = new WeightPaintManager();
  private weightPaintBrush = new WeightPaintBrush(this.weightPaintManager);
  private mixer: THREE.AnimationMixer | null = null;
  private clipCache = new Map<string, THREE.AnimationClip[]>();
  private modelSeq = 0;
  private skeletonSeq = 0;

  constructor() {
    this.modelGroup.name = "manual-rig-model";
    this.skeletonGroup.name = "manual-rig-skeleton";
    this.skinnedGroup.name = "manual-rig-skinned";
    this.scene.add(this.modelGroup, this.skeletonGroup, this.skinnedGroup);
    const ambient = new THREE.AmbientLight(0xffffff, 0.9);
    ambient.userData.stageLight = "ambient";
    this.scene.add(ambient);
    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(3, 5, 2);
    key.userData.stageLight = "key";
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x7c6cff, 0.8);
    rim.position.set(-4, 2, -3);
    rim.userData.stageLight = "rim";
    this.scene.add(rim);
    const grid = new THREE.GridHelper(10, 20, 0x2a3142, 0x171d2a);
    grid.position.y = -0.001;
    grid.userData.stageGrid = true;
    this.scene.add(grid);
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  getState = () => this.state;

  private emit() {
    this.state = { ...this.state, version: this.state.version + 1 };
    for (const listener of this.listeners) listener();
  }

  private patch(patch: Partial<RigState>) {
    this.state = { ...this.state, ...patch };
    this.emit();
  }

  async init(): Promise<void> {
    if (this.state.presets.length > 0) return;
    try {
      const presets = await loadRigPresets();
      this.patch({ presets });
    } catch (error) {
      this.patch({ error: error instanceof Error ? error.message : String(error) });
    }
  }

  setStep(step: RigStep) {
    this.patch({ step });
    if (step !== "test") this.stopPreview();
  }

  setError(error: string | null) {
    this.patch({ error });
  }

  private disposeModel(): void {
    for (const mesh of this.modelMeshes) {
      mesh.geometry.dispose();
      const material = mesh.material;
      if (Array.isArray(material)) material.forEach((m) => m.dispose());
      else material.dispose();
    }
    this.modelGroup.clear();
    this.modelMeshes = [];
  }

  private disposeSkinned(): void {
    this.skinnedGroup.clear();
    this.skinnedMeshes = [];
    this.skeleton = null;
    this.mixer = null;
    this.previewSnapshot = null;
    this.weightPaintManager.clear();
    this.patch({
      skinReady: false,
      skinDirty: false,
      weightPaintedCount: 0,
      weightUndoCount: 0,
      weightRedoCount: 0,
    });
  }

  private disposeSkeleton(): void {
    if (this.skeletonHelper) {
      this.scene.remove(this.skeletonHelper);
      this.skeletonHelper.geometry.dispose();
      (this.skeletonHelper.material as THREE.Material).dispose();
      this.skeletonHelper = null;
    }
    if (this.jointPoints) {
      this.scene.remove(this.jointPoints);
      this.jointPoints.geometry.dispose();
      (this.jointPoints.material as THREE.Material).dispose();
      this.jointPoints = null;
    }
    if (this.selectedMarker) {
      this.scene.remove(this.selectedMarker);
      this.selectedMarker.geometry.dispose();
      (this.selectedMarker.material as THREE.Material).dispose();
      this.selectedMarker = null;
    }
    this.skeletonGroup.clear();
    this.skeletonGroup.position.set(0, 0, 0);
    this.skeletonGroup.rotation.set(0, 0, 0);
    this.skeletonGroup.scale.set(1, 1, 1);
    this.bones = [];
    this.baseTransforms.clear();
    this.undoStack = [];
    this.redoStack = [];
    this.previewSnapshot = null;
    this.positionBoneName = null;
    this.patch({
      skeletonLoaded: false,
      bones: [],
      selectedBone: null,
      undoCount: 0,
      redoCount: 0,
    });
  }

  async loadModel(url: string, filename: string): Promise<void> {
    const seq = ++this.modelSeq;
    this.patch({ status: "loading", message: t("Loading model: {filename}…", { filename }), error: null });
    try {
      let root: THREE.Object3D;
      const lower = filename.toLowerCase();
      if (lower.endsWith(".fbx")) {
        root = await new FBXLoader().loadAsync(url);
      } else {
        const loader = new GLTFLoader();
        loader.setMeshoptDecoder(MeshoptDecoder);
        const gltf = await loader.loadAsync(url);
        root = gltf.scene;
      }
      if (seq !== this.modelSeq) return;
      root.updateMatrixWorld(true);
      const meshes: THREE.Mesh[] = [];
      root.traverse((object) => {
        const mesh = object as THREE.Mesh;
        if (!mesh.isMesh) return;
        if ((mesh as THREE.SkinnedMesh).isSkinnedMesh) return;
        meshes.push(mesh);
      });
      if (meshes.length === 0) throw new Error(t("No mesh found in the model."));
      this.disposeModel();
      this.disposeSkinned();
      this.modelGroup.visible = true;
      for (const mesh of meshes) {
        mesh.updateWorldMatrix(true, false);
        const geometry = mesh.geometry.clone();
        geometry.applyMatrix4(mesh.matrixWorld);
        if (!geometry.attributes.normal) geometry.computeVertexNormals();
        const material = Array.isArray(mesh.material)
          ? mesh.material.map((item) => item.clone())
          : mesh.material.clone();
        const next = new THREE.Mesh(geometry, material);
        next.name = mesh.name || `mesh-${this.modelMeshes.length}`;
        this.modelMeshes.push(next);
        this.modelGroup.add(next);
      }
      this.weightPaintManager.clear();
      this.patch({
        modelLoaded: true,
        modelName: filename,
        status: "ready",
        message: null,
        skinReady: false,
        skinDirty: false,
        frameVersion: this.state.frameVersion + 1,
        step: this.state.skeletonLoaded ? "joints" : "preset",
      });
      if (this.state.skeletonLoaded) this.autoFitSkeleton();
    } catch (error) {
      if (seq !== this.modelSeq) return;
      this.patch({
        status: "error",
        message: null,
        error: t("Failed to load model: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
      });
    }
  }

  async selectPreset(presetId: string, handType: HandVariant = this.state.handType): Promise<void> {
    const preset = this.state.presets.find((item) => item.id === presetId);
    if (!preset) return;
    const seq = ++this.skeletonSeq;
    this.patch({ status: "loading", message: t("Loading preset: {preset}…", { preset: preset.label }), error: null });
    try {
      const loader = new GLTFLoader();
      loader.setMeshoptDecoder(MeshoptDecoder);
      const gltf = await loader.loadAsync(preset.skeleton);
      if (seq !== this.skeletonSeq) return;
      this.stopPreview();
      this.disposeSkeleton();
      this.disposeSkinned();

      const root = gltf.scene;
      const allBones: THREE.Bone[] = [];
      root.traverse((object) => {
        if (object instanceof THREE.Bone) allBones.push(object);
      });
      if (presetId === "human") applyHandVariant(allBones, handType);
      const remaining: THREE.Bone[] = [];
      root.traverse((object) => {
        if (object instanceof THREE.Bone) remaining.push(object);
      });
      if (remaining.length === 0) throw new Error(t("The preset has no bones."));
      this.skeletonGroup.add(root);
      this.skeletonGroup.updateMatrixWorld(true);
      this.bones = remaining;
      this.positionBoneName = preset.position_bone || null;
      this.baseTransforms.clear();
      for (const bone of this.bones) {
        this.baseTransforms.set(bone.uuid, {
          position: bone.position.clone(),
          quaternion: bone.quaternion.clone(),
          scale: bone.scale.clone(),
        });
      }
      this.independent.set_rest_pose(new THREE.Skeleton(this.bones));
      this.patch({
        presetId,
        handType,
        skeletonLoaded: true,
        selectedBone: null,
        skeletonScale: 1,
        bones: this.buildBoneInfo(),
        status: "ready",
        message: null,
        undoCount: 0,
        redoCount: 0,
        clips: [],
        previewClipId: null,
        selectedClipIds: [],
      });
      this.createSkeletonVisuals();
      this.autoFitSkeleton();
      this.patch({
        step: this.state.modelLoaded ? "joints" : "model",
        frameVersion: this.state.frameVersion + 1,
      });
      void this.loadClipsForPreset(presetId);
    } catch (error) {
      if (seq !== this.skeletonSeq) return;
      this.patch({
        status: "error",
        message: null,
        error: t("Failed to load preset: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
      });
    }
  }

  private buildBoneInfo(): RigBoneInfo[] {
    const info: RigBoneInfo[] = [];
    for (const bone of this.bones) {
      let depth = 0;
      let parent = bone.parent;
      while (parent && parent instanceof THREE.Bone) {
        depth += 1;
        parent = parent.parent;
      }
      const boneParent =
        bone.parent && bone.parent instanceof THREE.Bone ? bone.parent.name : null;
      info.push({
        name: bone.name,
        parent: boneParent,
        depth,
        leaf: isLeafBone(bone),
      });
    }
    return info;
  }

  private createSkeletonVisuals(): void {
    if (this.skeletonHelper) {
      this.scene.remove(this.skeletonHelper);
      this.skeletonHelper.geometry.dispose();
      (this.skeletonHelper.material as THREE.Material).dispose();
    }
    const helper = new THREE.SkeletonHelper(this.skeletonGroup);
    const material = helper.material as THREE.LineBasicMaterial;
    material.color.setHex(0x22d3ee);
    material.opacity = 0.8;
    material.transparent = true;
    helper.renderOrder = 5;
    this.scene.add(helper);
    this.skeletonHelper = helper;

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute(
      "position",
      new THREE.BufferAttribute(new Float32Array(Math.max(1, this.bones.length) * 3), 3)
    );
    const points = new THREE.Points(
      geometry,
      new THREE.PointsMaterial({
        color: 0xffd166,
        size: 8,
        sizeAttenuation: false,
        depthTest: false,
        transparent: true,
        opacity: 0.95,
      })
    );
    points.renderOrder = 20;
    points.frustumCulled = false;
    this.scene.add(points);
    this.jointPoints = points;

    const markerGeometry = new THREE.SphereGeometry(1, 16, 12);
    const marker = new THREE.Mesh(
      markerGeometry,
      new THREE.MeshBasicMaterial({
        color: 0xff5fd8,
        depthTest: false,
        transparent: true,
        opacity: 0.9,
      })
    );
    marker.renderOrder = 30;
    marker.visible = false;
    this.scene.add(marker);
    this.selectedMarker = marker;
    this.updateBoneVisuals();
  }

  private modelBounds(): THREE.Box3 {
    const box = new THREE.Box3();
    if (this.state.skinReady && this.skinnedMeshes.length > 0) {
      box.expandByObject(this.skinnedGroup);
    } else if (this.modelMeshes.length > 0) {
      this.modelGroup.updateWorldMatrix(true, true);
      box.expandByObject(this.modelGroup);
    }
    return box;
  }

  private skeletonBounds(): THREE.Box3 {
    const box = new THREE.Box3();
    const point = new THREE.Vector3();
    for (const bone of this.bones) {
      bone.getWorldPosition(point);
      box.expandByPoint(point);
    }
    return box;
  }

  autoFitSkeleton(): void {
    if (!this.state.skeletonLoaded || !this.state.modelLoaded) return;
    this.stopPreview();
    this.skeletonGroup.position.set(0, 0, 0);
    this.skeletonGroup.updateMatrixWorld(true);
    for (const bone of this.bones) {
      const base = this.baseTransforms.get(bone.uuid);
      if (!base) continue;
      bone.position.copy(base.position);
      bone.quaternion.copy(base.quaternion);
      bone.scale.copy(base.scale);
    }
    this.skeletonGroup.updateMatrixWorld(true);
    const skelBox = this.skeletonBounds();
    const modelBox = this.modelBounds();
    const skelHeight = Math.max(skelBox.max.y - skelBox.min.y, 1e-4);
    const modelHeight = Math.max(modelBox.max.y - modelBox.min.y, 1e-4);
    const scale = Math.min(100, Math.max(0.01, modelHeight / skelHeight));
    this.applySkeletonScale(scale, false);
    this.alignSkeletonCenter();
    this.patch({ skeletonScale: scale, frameVersion: this.state.frameVersion + 1 });
  }

  private applySkeletonScale(scale: number, align = true): void {
    const safe = Math.min(100, Math.max(0.01, scale));
    for (const bone of this.bones) {
      const base = this.baseTransforms.get(bone.uuid);
      if (!base) continue;
      bone.position.copy(base.position).multiplyScalar(safe);
      bone.quaternion.copy(base.quaternion);
      bone.scale.copy(base.scale);
    }
    this.skeletonGroup.updateMatrixWorld(true);
    if (align) this.alignSkeletonCenter();
    this.markSkinDirty();
    this.updateBoneVisuals();
  }

  private alignSkeletonCenter(): void {
    const modelBox = this.modelBounds();
    if (modelBox.isEmpty()) return;
    this.skeletonGroup.position.set(0, 0, 0);
    this.skeletonGroup.updateMatrixWorld(true);
    const skelBox = this.skeletonBounds();
    if (skelBox.isEmpty()) return;
    const modelCenter = modelBox.getCenter(new THREE.Vector3());
    const skelCenter = skelBox.getCenter(new THREE.Vector3());
    this.skeletonGroup.position.set(
      modelCenter.x - skelCenter.x,
      modelBox.min.y - skelBox.min.y,
      modelCenter.z - skelCenter.z
    );
    this.skeletonGroup.updateMatrixWorld(true);
    this.updateBoneVisuals();
  }

  setSkeletonScale(scale: number): void {
    const now = performance.now();
    if (now - this.lastScaleUndoAt > 600) this.pushUndo();
    this.lastScaleUndoAt = now;
    this.applySkeletonScale(scale);
    this.patch({ skeletonScale: scale, frameVersion: this.state.frameVersion + 1 });
  }

  alignSkeleton(): void {
    this.pushUndo();
    this.autoFitSkeleton();
  }

  resetSkeleton(): void {
    this.alignSkeleton();
  }

  setHandType(handType: HandVariant): void {
    if (!this.state.presetId) {
      this.patch({ handType });
      return;
    }
    void this.selectPreset(this.state.presetId, handType);
  }

  findBone(name: string | null): THREE.Bone | null {
    if (!name) return null;
    return this.bones.find((bone) => bone.name === name) ?? null;
  }

  selectBone(name: string | null): void {
    const bone = this.findBone(name);
    this.patch({ selectedBone: bone?.name ?? null });
    this.updateBoneVisuals();
  }

  setMirrorMode(value: boolean) {
    this.patch({ mirrorMode: value });
  }

  setIndependentMovement(value: boolean) {
    this.independent.set_enabled(value);
    this.patch({ independentMovement: value });
  }

  setEditMode(mode: RigEditMode) {
    this.patch({ editMode: mode });
  }

  markSkinDirty(): void {
    if (this.state.skinReady) this.patch({ skinDirty: true });
  }

  getBoneWorldPosition(name: string): THREE.Vector3 | null {
    const bone = this.findBone(name);
    if (!bone) return null;
    this.skeletonGroup.updateMatrixWorld(true);
    const point = new THREE.Vector3();
    bone.getWorldPosition(point);
    return point;
  }

  getBonesForPicking(): { name: string; world: THREE.Vector3 }[] {
    this.skeletonGroup.updateMatrixWorld(true);
    const point = new THREE.Vector3();
    return this.bones.map((bone) => {
      bone.getWorldPosition(point);
      return { name: bone.name, world: point.clone() };
    });
  }

  private findMirrorBone(bone: THREE.Bone): THREE.Bone | undefined {
    const base = calculateBoneBaseName(bone.name);
    return this.bones.find(
      (candidate) =>
        candidate !== bone && calculateBoneBaseName(candidate.name) === base
    );
  }

  private applyMirror(bone: THREE.Bone): void {
    if (!this.state.mirrorMode) return;
    const mirror = this.findMirrorBone(bone);
    if (!mirror) return;
    mirror.position.set(-bone.position.x, bone.position.y, bone.position.z);
    const euler = new THREE.Euler(bone.rotation.x, -bone.rotation.y, -bone.rotation.z);
    mirror.quaternion.setFromEuler(euler);
    mirror.updateWorldMatrix(true, true);
  }

  private captureSnapshot(): RigSnapshot {
    return {
      bones: snapshotBones(this.bones),
      skeleton: captureObjectTransform(this.skeletonGroup),
      model: captureObjectTransform(this.modelGroup),
      skeletonScale: this.state.skeletonScale,
    };
  }

  private restoreSnapshot(snapshot: RigSnapshot): void {
    restoreBones(this.bones, snapshot.bones);
    applyObjectTransform(this.skeletonGroup, snapshot.skeleton);
    applyObjectTransform(this.modelGroup, snapshot.model);
    this.skeletonGroup.updateMatrixWorld(true);
    this.modelGroup.updateMatrixWorld(true);
    this.markSkinDirty();
    this.updateBoneVisuals();
    this.lastScaleUndoAt = 0;
    this.patch({ skeletonScale: snapshot.skeletonScale });
  }

  pushUndo(): void {
    this.undoStack.push(this.captureSnapshot());
    if (this.undoStack.length > 50) this.undoStack.shift();
    this.redoStack = [];
    this.lastScaleUndoAt = 0;
    this.patch({ undoCount: this.undoStack.length, redoCount: 0 });
  }

  undo(): void {
    this.stopPreview();
    const previous = this.undoStack.pop();
    if (!previous) return;
    this.redoStack.push(this.captureSnapshot());
    this.restoreSnapshot(previous);
    this.patch({ undoCount: this.undoStack.length, redoCount: this.redoStack.length });
  }

  redo(): void {
    this.stopPreview();
    const next = this.redoStack.pop();
    if (!next) return;
    this.undoStack.push(this.captureSnapshot());
    this.restoreSnapshot(next);
    this.patch({ undoCount: this.undoStack.length, redoCount: this.redoStack.length });
  }

  beginBoneDrag(boneName: string | null = this.state.selectedBone): void {
    const bone = this.findBone(boneName);
    if (!bone) return;
    this.dragBone = bone;
    this.dragMirrorBone = this.state.mirrorMode ? this.findMirrorBone(bone) : undefined;
    this.pushUndo();
    if (this.state.independentMovement) {
      this.independent.record_drag_start(bone, this.dragMirrorBone);
    }
  }

  onBoneTransformed(): void {
    const bone = this.dragBone ?? this.findBone(this.state.selectedBone);
    if (!bone) return;
    this.applyMirror(bone);
    if (this.state.independentMovement) {
      this.independent.apply(bone, this.dragMirrorBone);
    }
    this.skeletonGroup.updateMatrixWorld(true);
    this.markSkinDirty();
    this.updateBoneVisuals();
  }

  endBoneDrag(): void {
    const bone = this.dragBone;
    if (!bone) return;
    if (this.state.independentMovement) {
      this.independent.finalize_drop(bone, this.dragMirrorBone);
    }
    this.applyMirror(bone);
    this.skeletonGroup.updateMatrixWorld(true);
    this.markSkinDirty();
    this.updateBoneVisuals();
    this.dragBone = null;
    this.dragMirrorBone = undefined;
  }

  moveBoneToWorld(boneName: string, worldPoint: THREE.Vector3): void {
    const bone = this.findBone(boneName);
    if (!bone || !bone.parent) return;
    const local = worldPoint.clone();
    bone.parent.worldToLocal(local);
    bone.position.copy(local);
    bone.updateWorldMatrix(true, true);
    this.applyMirror(bone);
    if (this.state.independentMovement) {
      this.independent.apply(bone, this.dragMirrorBone);
    }
    this.markSkinDirty();
    this.updateBoneVisuals();
  }

  refreshAfterModelTransform(): void {
    this.skeletonGroup.updateMatrixWorld(true);
    this.modelGroup.updateMatrixWorld(true);
    this.markSkinDirty();
    this.updateBoneVisuals();
  }

  updateBoneVisuals(): void {
    if (this.jointPoints) {
      const attr = this.jointPoints.geometry.attributes.position as THREE.BufferAttribute;
      const array = attr.array as Float32Array;
      const point = new THREE.Vector3();
      this.skeletonGroup.updateMatrixWorld(true);
      for (let i = 0; i < this.bones.length; i++) {
        this.bones[i].getWorldPosition(point);
        array[i * 3] = point.x;
        array[i * 3 + 1] = point.y;
        array[i * 3 + 2] = point.z;
      }
      attr.needsUpdate = true;
    }
    if (this.selectedMarker) {
      const bone = this.findBone(this.state.selectedBone);
      if (!bone) {
        this.selectedMarker.visible = false;
      } else {
        const point = new THREE.Vector3();
        bone.getWorldPosition(point);
        const modelBox = this.modelBounds();
        const size = modelBox.isEmpty() ? 1 : Math.max(modelBox.max.x - modelBox.min.x, modelBox.max.y - modelBox.min.y, modelBox.max.z - modelBox.min.z);
        this.selectedMarker.position.copy(point);
        this.selectedMarker.scale.setScalar(Math.max(0.005, size * 0.012));
        this.selectedMarker.visible = true;
      }
    }
  }

  async bindSkin(): Promise<void> {
    if (!this.state.modelLoaded || !this.state.skeletonLoaded) return;
    if (this.state.skinning) return;
    this.stopPreview();
    this.patch({ skinning: true, skinProgress: 0, error: null });
    try {
      this.modelGroup.updateMatrixWorld(true);
      this.skeletonGroup.updateMatrixWorld(true);
      const skeleton = new THREE.Skeleton(this.bones);
      this.skeleton = skeleton;
      this.skinnedGroup.clear();
      this.skinnedMeshes = [];
      const colors = generateDeterministicBoneColors(180);
      const total = this.modelMeshes.length;
      for (let index = 0; index < total; index++) {
        const source = this.modelMeshes[index];
        const geometry = source.geometry.clone();
        geometry.applyMatrix4(source.matrixWorld);
        const algorithm = new SkinningAlgorithm(
          this.skeletonGroup,
          this.state.presetId || "human"
        );
        algorithm.set_geometry(geometry);
        algorithm.set_head_weight_correction_enabled(this.state.headCorrection);
        algorithm.set_preview_plane_height(this.state.headPlaneHeight);
        const [indices, weights] = algorithm.calculate_indexes_and_weights();
        WeightPaintManager.apply_overrides(
          this.weightPaintManager.overrides_for_skin(),
          index,
          this.bones,
          indices,
          weights
        );
        geometry.setAttribute("skinIndex", new THREE.Uint16BufferAttribute(indices, 4));
        geometry.setAttribute("skinWeight", new THREE.Float32BufferAttribute(weights, 4));
        const colorArray = new Float32Array((geometry.attributes.position.count) * 3);
        for (let v = 0; v < geometry.attributes.position.count; v++) {
          const color = colors[indices[v * 4]] ?? new THREE.Vector3(1, 1, 1);
          colorArray[v * 3] = color.x;
          colorArray[v * 3 + 1] = color.y;
          colorArray[v * 3 + 2] = color.z;
        }
        geometry.setAttribute("color", new THREE.BufferAttribute(colorArray, 3));
        const material = Array.isArray(source.material)
          ? source.material.map((item) => item.clone())
          : source.material.clone();
        const skinned = new THREE.SkinnedMesh(geometry, material);
        skinned.name = `skinned-${index}`;
        skinned.userData.geometry_index = index;
        skinned.userData.originalMaterial = material;
        skinned.frustumCulled = false;
        skinned.bind(skeleton, new THREE.Matrix4());
        this.skinnedMeshes.push(skinned);
        this.skinnedGroup.add(skinned);
        skinned.updateMatrixWorld(true);
        this.patch({ skinProgress: (index + 1) / Math.max(1, total) });
        await new Promise((resolve) => window.setTimeout(resolve, 0));
      }
      this.modelGroup.visible = false;
      this.skinnedGroup.visible = true;
      this.applyMaterialPreview();
      this.patch({
        skinReady: true,
        skinDirty: false,
        skinning: false,
        skinProgress: 1,
        step: "weights",
        weightPaintBone: this.state.weightPaintBone ?? this.bones.find((b) => !isLeafBone(b) && b.name !== "root")?.name ?? null,
        frameVersion: this.state.frameVersion + 1,
        weightPaintedCount: this.weightPaintManager.painted_vertex_count(),
      });
    } catch (error) {
      this.patch({
        skinning: false,
        error: t("Bind/skinning failed: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
      });
    }
  }

  private applyMaterialPreview(): void {
    const preview = this.state.weightPreview || this.state.weightPaintEnabled;
    for (const mesh of this.skinnedMeshes) {
      mesh.material = preview
        ? this.previewMaterial
        : (mesh.userData.originalMaterial as THREE.Material | THREE.Material[]);
    }
  }

  setHeadCorrection(enabled: boolean): void {
    this.patch({ headCorrection: enabled });
  }

  setHeadPlaneHeight(height: number): void {
    this.patch({ headPlaneHeight: height });
  }

  setWeightPreview(enabled: boolean): void {
    this.patch({ weightPreview: enabled });
    this.applyMaterialPreview();
  }

  setWeightPaintEnabled(enabled: boolean): void {
    this.weightPaintBrush.finish_stroke(this.skinnedMeshes);
    this.patch({
      weightPaintEnabled: enabled,
      weightUndoCount: this.weightPaintManager.can_undo() ? 1 : 0,
      weightRedoCount: this.weightPaintManager.can_redo() ? 1 : 0,
    });
    this.applyMaterialPreview();
  }

  setWeightPaintBone(name: string | null): void {
    this.patch({ weightPaintBone: name });
  }

  setWeightPaintMode(mode: WeightPaintMode): void {
    this.weightPaintBrush.mode = mode;
    this.patch({ weightPaintMode: mode });
  }

  setWeightBrushRadius(radius: number): void {
    this.weightPaintBrush.radius_px = radius;
    this.patch({ weightBrushRadius: radius });
  }

  setWeightBrushStrength(strength: number): void {
    this.weightPaintBrush.strength = strength;
    this.patch({ weightBrushStrength: strength });
  }

  setWeightMirror(enabled: boolean): void {
    this.weightPaintBrush.mirror_enabled = enabled;
    this.patch({ weightMirror: enabled });
  }

  beginWeightStroke(): void {
    if (!this.state.weightPaintEnabled) return;
    this.weightPaintBrush.begin_stroke();
  }

  paintAt(intersection: THREE.Intersection, camera: THREE.PerspectiveCamera): boolean {
    if (!this.state.weightPaintEnabled || !this.state.weightPaintBone) return false;
    const changed = this.weightPaintBrush.paint(
      intersection,
      camera,
      this.state.weightPaintBone,
      this.bones
    );
    if (changed) {
      this.patch({ weightPaintedCount: this.weightPaintManager.painted_vertex_count() });
    }
    return changed;
  }

  endWeightStroke(): void {
    this.weightPaintBrush.finish_stroke(this.skinnedMeshes as unknown as THREE.Mesh[]);
    this.patch({
      weightPaintedCount: this.weightPaintManager.painted_vertex_count(),
      weightUndoCount: this.weightPaintManager.can_undo() ? 1 : 0,
      weightRedoCount: this.weightPaintManager.can_redo() ? 1 : 0,
    });
  }

  undoWeightStroke(): void {
    if (!this.weightPaintManager.undo()) return;
    this.syncWeightColors();
    this.patch({
      weightPaintedCount: this.weightPaintManager.painted_vertex_count(),
      weightUndoCount: this.weightPaintManager.can_undo() ? 1 : 0,
      weightRedoCount: this.weightPaintManager.can_redo() ? 1 : 0,
    });
  }

  redoWeightStroke(): void {
    if (!this.weightPaintManager.redo()) return;
    this.syncWeightColors();
    this.patch({
      weightPaintedCount: this.weightPaintManager.painted_vertex_count(),
      weightUndoCount: this.weightPaintManager.can_undo() ? 1 : 0,
      weightRedoCount: this.weightPaintManager.can_redo() ? 1 : 0,
    });
  }

  async clearWeightPaint(): Promise<void> {
    this.weightPaintManager.clear();
    await this.bindSkin();
  }

  private syncWeightColors(): void {
    const colors = generateDeterministicBoneColors(180);
    for (const mesh of this.skinnedMeshes) {
      const skinIndex = mesh.geometry.attributes.skinIndex;
      const color = mesh.geometry.attributes.color as THREE.BufferAttribute | undefined;
      if (!skinIndex || !color) continue;
      const indices = skinIndex.array as ArrayLike<number>;
      const array = color.array as Float32Array;
      for (let v = 0; v < color.count; v++) {
        const c = colors[indices[v * 4]] ?? new THREE.Vector3(1, 1, 1);
        array[v * 3] = c.x;
        array[v * 3 + 1] = c.y;
        array[v * 3 + 2] = c.z;
      }
      color.needsUpdate = true;
    }
  }

  updateBrushCursor(point: THREE.Vector3 | null, camera: THREE.PerspectiveCamera): void {
    if (!this.brushRing) {
      const geometry = new THREE.RingGeometry(0.9, 1, 40);
      const material = new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.75,
        side: THREE.DoubleSide,
        depthTest: false,
      });
      const ring = new THREE.Mesh(geometry, material);
      ring.renderOrder = 40;
      ring.visible = false;
      this.scene.add(ring);
      this.brushRing = ring;
    }
    const ring = this.brushRing;
    if (!point || !this.state.weightPaintEnabled) {
      ring.visible = false;
      return;
    }
    const forward = camera.getWorldDirection(new THREE.Vector3());
    const depth = point.clone().sub(camera.position).dot(forward);
    const worldPerPixel =
      (2 * depth * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2)) /
      Math.max(1, window.innerHeight);
    const radius = Math.max(0.001, this.weightPaintBrush.radius_px * Math.abs(worldPerPixel));
    ring.position.copy(point);
    ring.lookAt(camera.position);
    ring.scale.setScalar(radius);
    ring.visible = true;
  }

  async loadClipsForPreset(presetId: string): Promise<void> {
    try {
      const catalog = await loadCatalog();
      const clips = catalog.clips.filter((clip) => clip.rig === presetId);
      this.patch({ clips });
    } catch {
      this.patch({ clips: [] });
    }
  }

  private async clipAnimations(clipId: string): Promise<THREE.AnimationClip[]> {
    const cached = this.clipCache.get(clipId);
    if (cached) return cached;
    const clip = this.state.clips.find((item) => item.id === clipId);
    if (!clip) return [];
    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    const gltf = await loader.loadAsync(clip.url);
    this.clipCache.set(clipId, gltf.animations);
    return gltf.animations;
  }

  private rootBoneName(): string | null {
    const root = this.bones.find((bone) => !bone.parent || !(bone.parent as THREE.Bone).isBone);
    return root?.name ?? this.bones[0]?.name ?? null;
  }

  /**
   * Adapts a catalog clip (authored on the original preset skeleton) to the
   * current fitted/edited skeleton: keeps rotations, keeps the position track
   * of the rig's position bone (and the root for root-motion clips) rescaled to
   * the current rest pose, and drops the remaining translation/scale tracks that
   * would otherwise snap the skeleton back to the original size.
   */
  private adaptClip(clip: THREE.AnimationClip, meta?: CatalogClip): THREE.AnimationClip {
    const positionBone = this.positionBoneName;
    const rootBone = this.rootBoneName();
    const keepRootPosition = Boolean(meta?.rootMotion);
    const scale = this.state.skeletonScale || 1;
    const tracks: THREE.KeyframeTrack[] = [];
    for (const track of clip.tracks) {
      const dot = track.name.lastIndexOf(".");
      if (dot < 0) continue;
      const nodeName = track.name.slice(0, dot);
      const property = track.name.slice(dot + 1);
      const bone = this.findBone(nodeName);
      if (!bone) continue;
      if (property === "quaternion") {
        tracks.push(track.clone());
        continue;
      }
      if (property !== "position") continue;
      const keep = nodeName === positionBone || (keepRootPosition && nodeName === rootBone);
      if (!keep) continue;
      const base = this.baseTransforms.get(bone.uuid);
      const adapted = track.clone() as THREE.VectorKeyframeTrack;
      const values = adapted.values;
      const sx = base?.position.x ?? 0;
      const sy = base?.position.y ?? 0;
      const sz = base?.position.z ?? 0;
      const tx = bone.position.x;
      const ty = bone.position.y;
      const tz = bone.position.z;
      for (let i = 0; i < values.length; i += 3) {
        values[i] = tx + (values[i] - sx) * scale;
        values[i + 1] = ty + (values[i + 1] - sy) * scale;
        values[i + 2] = tz + (values[i + 2] - sz) * scale;
      }
      tracks.push(adapted);
    }
    return new THREE.AnimationClip(clip.name, clip.duration, tracks);
  }

  async previewClip(clipId: string): Promise<void> {
    if (!this.state.skeletonLoaded) return;
    try {
      const anyClips = await this.clipAnimations(clipId);
      if (anyClips.length === 0) return;
      this.stopPreview();
      const adapted = this.adaptClip(
        anyClips[0],
        this.state.clips.find((item) => item.id === clipId)
      );
      if (adapted.tracks.length === 0) return;
      this.previewSnapshot = snapshotBones(this.bones);
      const mixer = new THREE.AnimationMixer(this.skeletonGroup);
      this.mixer = mixer;
      const action = mixer.clipAction(adapted);
      action.setLoop(THREE.LoopRepeat, Infinity);
      action.play();
      this.patch({ previewClipId: clipId });
    } catch (error) {
      this.patch({
        error: t("Failed to play clip: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
      });
    }
  }

  stopPreview(): void {
    if (this.mixer) {
      this.mixer.stopAllAction();
      this.mixer = null;
    }
    if (this.previewSnapshot) {
      restoreBones(this.bones, this.previewSnapshot);
      this.previewSnapshot = null;
      this.skeletonGroup.updateMatrixWorld(true);
      this.updateBoneVisuals();
    }
    if (this.state.previewClipId) this.patch({ previewClipId: null });
  }

  toggleClipSelection(clipId: string): void {
    const selected = new Set(this.state.selectedClipIds);
    if (selected.has(clipId)) selected.delete(clipId);
    else selected.add(clipId);
    this.patch({ selectedClipIds: Array.from(selected) });
  }

  update(delta: number): void {
    if (this.mixer && this.state.previewClipId) this.mixer.update(delta);
    this.updateBoneVisuals();
  }

  exportLayout(): Record<string, unknown> {
    const bones: Record<string, unknown> = {};
    for (const bone of this.bones) {
      const world = this.getBoneWorldPosition(bone.name);
      let parentName: string | null = null;
      let parent = bone.parent;
      while (parent && !(parent instanceof THREE.Bone)) parent = parent.parent;
      if (parent instanceof THREE.Bone) parentName = parent.name;
      bones[bone.name] = {
        parent: parentName,
        head: world ? [world.x, world.y, world.z] : [0, 0, 0],
        position: [bone.position.x, bone.position.y, bone.position.z],
        quaternion: [bone.quaternion.x, bone.quaternion.y, bone.quaternion.z, bone.quaternion.w],
        scale: [bone.scale.x, bone.scale.y, bone.scale.z],
      };
    }
    const overrides: Record<string, Record<string, unknown>> = {};
    for (const [geometryIndex, vertices] of this.weightPaintManager.overrides_for_skin()) {
      const geometry: Record<string, unknown> = {};
      for (const [vertexIndex, influences] of vertices) {
        geometry[String(vertexIndex)] = influences.map((item) => ({
          bone: item.bone_name,
          weight: item.weight,
        }));
      }
      overrides[String(geometryIndex)] = geometry;
    }
    return {
      version: 1,
      preset: this.state.presetId,
      hand_variant: this.state.handType,
      meshes: this.modelMeshes.map((mesh) => mesh.name),
      skeleton: {
        scale: this.state.skeletonScale,
        offset: [
          this.skeletonGroup.position.x,
          this.skeletonGroup.position.y,
          this.skeletonGroup.position.z,
        ],
        rotation_deg: [
          THREE.MathUtils.radToDeg(this.skeletonGroup.rotation.x),
          THREE.MathUtils.radToDeg(this.skeletonGroup.rotation.y),
          THREE.MathUtils.radToDeg(this.skeletonGroup.rotation.z),
        ],
        bones,
      },
      skinning: {
        head_correction: this.state.headCorrection,
        head_plane_height: this.state.headPlaneHeight,
      },
      weight_overrides: overrides,
      clips: this.state.selectedClipIds,
    };
  }

  async importLayout(layout: Record<string, unknown>): Promise<void> {
    const presetId = String(layout.preset || "");
    const hand = String(layout.hand_variant || "all-fingers") as HandVariant;
    if (!presetId) throw new Error(t("Layout without a preset."));
    await this.selectPreset(presetId, hand);
    const skeleton = (layout.skeleton || {}) as Record<string, unknown>;
    const offset = Array.isArray(skeleton.offset) ? skeleton.offset : [0, 0, 0];
    const rotation = Array.isArray(skeleton.rotation_deg) ? skeleton.rotation_deg : [0, 0, 0];
    this.skeletonGroup.position.set(
      Number(offset[0] || 0),
      Number(offset[1] || 0),
      Number(offset[2] || 0)
    );
    this.skeletonGroup.rotation.set(
      THREE.MathUtils.degToRad(Number(rotation[0] || 0)),
      THREE.MathUtils.degToRad(Number(rotation[1] || 0)),
      THREE.MathUtils.degToRad(Number(rotation[2] || 0))
    );
    const bones = (skeleton.bones || {}) as Record<string, Record<string, unknown>>;
    this.skeletonGroup.updateMatrixWorld(true);
    for (const bone of this.bones) {
      const data = bones[bone.name];
      if (!data) continue;
      if (Array.isArray(data.position) && data.position.length >= 3) {
        bone.position.set(Number(data.position[0]), Number(data.position[1]), Number(data.position[2]));
      }
      if (Array.isArray(data.quaternion) && data.quaternion.length >= 4) {
        bone.quaternion.set(
          Number(data.quaternion[0]),
          Number(data.quaternion[1]),
          Number(data.quaternion[2]),
          Number(data.quaternion[3])
        );
      }
      if (Array.isArray(data.scale) && data.scale.length >= 3) {
        bone.scale.set(Number(data.scale[0]), Number(data.scale[1]), Number(data.scale[2]));
      }
    }
    this.skeletonGroup.updateMatrixWorld(true);
    const skinning = (layout.skinning || {}) as Record<string, unknown>;
    const importedOverrides = new Map<number, Map<number, { bone_name: string; weight: number }[]>>();
    const rawOverrides = (layout.weight_overrides || {}) as Record<string, Record<string, unknown>>;
    for (const [geometryKey, vertices] of Object.entries(rawOverrides)) {
      const geometryMap = new Map<number, { bone_name: string; weight: number }[]>();
      if (vertices && typeof vertices === "object") {
        for (const [vertexKey, influences] of Object.entries(vertices)) {
          if (!Array.isArray(influences)) continue;
          geometryMap.set(
            Number(vertexKey),
            influences
              .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === "object"))
              .map((item) => ({
                bone_name: String(item.bone || ""),
                weight: Number(item.weight || 0),
              }))
              .filter((item) => item.bone_name && item.weight > 0)
          );
        }
      }
      importedOverrides.set(Number(geometryKey), geometryMap);
    }
    this.weightPaintManager.load_overrides(importedOverrides);
    const clips = Array.isArray(layout.clips) ? layout.clips.map(String) : [];
    this.patch({
      skeletonScale: Number(skeleton.scale || this.state.skeletonScale),
      headCorrection: Boolean(skinning.head_correction),
      headPlaneHeight: Number(skinning.head_plane_height || 1.4),
      selectedClipIds: clips,
      skinDirty: this.state.skinReady,
      step: "joints",
      frameVersion: this.state.frameVersion + 1,
      weightPaintedCount: this.weightPaintManager.painted_vertex_count(),
    });
    this.markSkinDirty();
    this.updateBoneVisuals();
  }

  async exportGlb(): Promise<Blob> {
    if (!this.state.skinReady || !this.skeleton) {
      throw new Error(t("Bind/skin before exporting."));
    }
    this.stopPreview();
    this.patch({ exporting: true });
    try {
      const previewWasOn = this.state.weightPreview || this.state.weightPaintEnabled;
      for (const mesh of this.skinnedMeshes) {
        mesh.material = mesh.userData.originalMaterial as THREE.Material | THREE.Material[];
        mesh.visible = true;
      }
      const animations: THREE.AnimationClip[] = [];
      for (const clipId of this.state.selectedClipIds) {
        const clips = await this.clipAnimations(clipId);
        const meta = this.state.clips.find((item) => item.id === clipId);
        for (const clip of clips) {
          const adapted = this.adaptClip(clip, meta);
          if (adapted.tracks.length > 0) animations.push(adapted);
        }
      }
      const exportRoot = new THREE.Group();
      const wasSkeletonInScene = this.skeletonGroup.parent === this.scene;
      const wasSkinnedInScene = this.skinnedGroup.parent === this.scene;
      exportRoot.add(this.skeletonGroup);
      exportRoot.add(this.skinnedGroup);
      exportRoot.updateMatrixWorld(true);
      try {
        const exporter = new GLTFExporter();
        const result = await exporter.parseAsync(exportRoot, {
          binary: true,
          onlyVisible: true,
          animations,
        });
        if (!(result instanceof ArrayBuffer)) throw new Error(t("Exporter did not return binary GLB."));
        return new Blob([result], { type: "model/gltf-binary" });
      } finally {
        if (wasSkeletonInScene) this.scene.add(this.skeletonGroup);
        if (wasSkinnedInScene) this.scene.add(this.skinnedGroup);
        if (previewWasOn) this.applyMaterialPreview();
      }
    } finally {
      this.patch({ exporting: false });
    }
  }
}

export const manualRigEngine = new ManualRigEngine();
