import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { FBXLoader } from "three/examples/jsm/loaders/FBXLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { clone as cloneSkeleton } from "three/examples/jsm/utils/SkeletonUtils.js";
import type { SkeletonKind } from "./kinds";
import {
  autoMapBones,
  classifyBoneNames,
  FINGER_SLOT_RE,
  isHelperBone,
  isLeafBone,
  slotForBone,
} from "./boneMapping";
import { parseTrackName, retargetWorldClip, skeletonHeightRatio } from "./retarget";
import { readStoredLocale, translate } from "../i18n";
import { ensureStageLights } from "../components/canvas/viewerStage";

export { parseTrackName } from "./retarget";
export { slotForBone } from "./boneMapping";

const t = (key: string, params?: Record<string, string | number>) =>
  translate(readStoredLocale() ?? "en", key, params);

/**
 * Studio animation engine (client-side).
 *
 * Loads a rigged target model and a source model with clips, correlates the
 * bones (auto by name + manual) and applies retargeting. Keeps its own scene
 * for the viewport (target clone + mixer) and exports a combined GLB.
 */

export type RetargetMode = "retarget" | "simple";

export interface BoneInfo {
  name: string;
  parent: string | null;
  depth: number;
  slot: string | null;
  animated: boolean;
}

export interface MappingIssue {
  kind: "missing-source" | "missing-target" | "duplicate-target" | "unmapped-animated";
  source: string;
  target?: string;
  message: string;
}

export interface ModelAdjust {
  scale: number;
  rotation: [number, number, number];
  position: [number, number, number];
}

export function defaultModelAdjust(): ModelAdjust {
  return { scale: 1, rotation: [0, 0, 0], position: [0, 0, 0] };
}

export interface LoadedModel {
  root: THREE.Object3D;
  animations: THREE.AnimationClip[];
  bones: THREE.Bone[];
  restQuat: Map<string, THREE.Quaternion>;
  restPos: Map<string, THREE.Vector3>;
  restScale: Map<string, THREE.Vector3>;
  restWorld: Map<string, THREE.Vector3>;
  parentOf: Map<string, string | null>;
  rootBone: string | null;
  rootParentMatrix: THREE.Matrix4;
  rootParentQuat: THREE.Quaternion;
  kind: SkeletonKind;
  trackNodes: string[];
}

export interface ClipInfo {
  key: string;
  name: string;
  duration: number;
  origin: "source" | "target";
  selected: boolean;
}

export type MappingSource = "name" | "position" | "hybrid" | "manual";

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
  targetKind: SkeletonKind | null;
  targetBones: string[];
  sourceBones: string[];
  targetBoneInfo: BoneInfo[];
  sourceBoneInfo: BoneInfo[];
  sourceMoments: string[];
  mapping: Record<string, string>;
  mappingIssues: MappingIssue[];
  mappingSource: MappingSource | null;
  mappedBones: number;
  usableClips: number;
  clips: ClipInfo[];
  selectedClips: string[];
  activeClip: string | null;
  selectedSourceBone: string | null;
  selectedTargetBone: string | null;
  targetAdjust: ModelAdjust;
  sourceAdjust: ModelAdjust;
  showSourceGhost: boolean;
  showTargetSkeleton: boolean;
  showMappingLines: boolean;
  ghostVersion: number;
  mode: RetargetMode;
  rootMotion: boolean;
  duration: number;
  previewVersion: number;
}

export function validateMapping(
  mapping: Record<string, string>,
  sourceBones: string[],
  targetBones: string[],
  sourceInfo?: BoneInfo[]
): MappingIssue[] {
  const sourceSet = new Set(sourceBones);
  const targetSet = new Set(targetBones);
  const issues: MappingIssue[] = [];
  const byTarget = new Map<string, string[]>();
  for (const [source, target] of Object.entries(mapping)) {
    if (!sourceSet.has(source)) {
      issues.push({
        kind: "missing-source",
        source,
        target,
        message: t("Source \"{source}\" does not exist in the current animation.", { source }),
      });
    }
    if (!targetSet.has(target)) {
      issues.push({
        kind: "missing-target",
        source,
        target,
        message: t("Target \"{target}\" does not exist in the current model.", { target }),
      });
    }
    const list = byTarget.get(target) || [];
    list.push(source);
    byTarget.set(target, list);
  }
  for (const [target, sources] of byTarget) {
    if (sources.length <= 1) continue;
    for (const source of sources) {
      issues.push({
        kind: "duplicate-target",
        source,
        target,
        message: t("Target \"{target}\" is mapped by more than one bone ({sources}).", {
          target,
          sources: sources.join(", "),
        }),
      });
    }
  }
  if (sourceInfo) {
    for (const bone of sourceInfo) {
      if (!bone.animated || mapping[bone.name]) continue;
      if (!bone.slot || isLeafBone(bone.name) || isHelperBone(bone.name)) continue;
      if (issues.some((issue) => issue.kind === "unmapped-animated" && issue.source === bone.name)) continue;
      issues.push({
        kind: "unmapped-animated",
        source: bone.name,
        message: t("Animated bone \"{source}\" is not mapped.", { source: bone.name }),
      });
    }
  }
  return issues;
}

function normalizeMapping(
  mapping: Record<string, string>,
  sourceBones: string[],
  targetBones: string[]
): Record<string, string> {
  const sourceSet = new Set(sourceBones);
  const targetSet = new Set(targetBones);
  const usedTargets = new Set<string>();
  const result: Record<string, string> = {};
  for (const [source, target] of Object.entries(mapping)) {
    if (!sourceSet.has(source) || !targetSet.has(target)) continue;
    if (usedTargets.has(target)) continue;
    usedTargets.add(target);
    result[source] = target;
  }
  return result;
}

function buildBoneInfo(model: LoadedModel, includeTrackNodes: boolean): BoneInfo[] {
  const names: string[] = [];
  const seen = new Set<string>();
  for (const bone of model.bones) {
    if (seen.has(bone.name)) continue;
    seen.add(bone.name);
    names.push(bone.name);
  }
  if (includeTrackNodes) {
    for (const node of model.trackNodes) {
      if (seen.has(node)) continue;
      seen.add(node);
      names.push(node);
    }
  }
  const animated = new Set(model.trackNodes);
  const depthOf = (name: string): number => {
    let depth = 0;
    let parent = model.parentOf.get(name) ?? null;
    const guard = new Set<string>();
    while (parent && !guard.has(parent)) {
      guard.add(parent);
      depth += 1;
      parent = model.parentOf.get(parent) ?? null;
    }
    return depth;
  };
  const parentMap: Record<string, string | null> = {};
  for (const name of names) parentMap[name] = model.parentOf.get(name) ?? null;
  const slots = classifyBoneNames(names, parentMap);
  return names.map((name) => ({
    name,
    parent: model.parentOf.get(name) ?? null,
    depth: depthOf(name),
    slot: slots[name] ?? slotForBone(name),
    animated: animated.has(name),
  }));
}

function applyModelAdjust(root: THREE.Object3D, adjust: ModelAdjust): void {
  const scale = Number.isFinite(adjust.scale) && adjust.scale > 0 ? adjust.scale : 1;
  root.scale.multiplyScalar(scale);
  root.rotation.x += THREE.MathUtils.degToRad(adjust.rotation[0] || 0);
  root.rotation.y += THREE.MathUtils.degToRad(adjust.rotation[1] || 0);
  root.rotation.z += THREE.MathUtils.degToRad(adjust.rotation[2] || 0);
  root.position.x += adjust.position[0] || 0;
  root.position.y += adjust.position[1] || 0;
  root.position.z += adjust.position[2] || 0;
  root.updateMatrixWorld(true);
}

function adjustPoint(point: THREE.Vector3, adjust: ModelAdjust): THREE.Vector3 {
  const scale = Number.isFinite(adjust.scale) && adjust.scale > 0 ? adjust.scale : 1;
  const euler = new THREE.Euler(
    THREE.MathUtils.degToRad(adjust.rotation[0] || 0),
    THREE.MathUtils.degToRad(adjust.rotation[1] || 0),
    THREE.MathUtils.degToRad(adjust.rotation[2] || 0),
    "XYZ"
  );
  return point
    .clone()
    .multiplyScalar(scale)
    .applyEuler(euler)
    .add(new THREE.Vector3(adjust.position[0] || 0, adjust.position[1] || 0, adjust.position[2] || 0));
}

function landmarkHips(model: LoadedModel): THREE.Vector3 | null {
  const name = pickHips(model);
  return name ? model.restWorld.get(name)?.clone() ?? null : null;
}

function landmarkHead(model: LoadedModel): THREE.Vector3 | null {
  const named = model.bones.find((bone) => slotForBone(bone.name) === "head");
  if (named) {
    const point = model.restWorld.get(named.name);
    if (point) return point.clone();
  }
  let best: THREE.Vector3 | null = null;
  for (const bone of model.bones) {
    const point = model.restWorld.get(bone.name);
    if (!point) continue;
    if (!best || point.y > best.y) best = point.clone();
  }
  return best;
}

function landmarkSide(model: LoadedModel, side: "left" | "right"): THREE.Vector3 | null {
  const prefix = side === "left" ? "left_" : "right_";
  const candidates = model.bones.filter((bone) => (slotForBone(bone.name) || "").startsWith(prefix));
  const preferred =
    candidates.find((bone) => (slotForBone(bone.name) || "").includes("shoulder")) ||
    candidates.find((bone) => (slotForBone(bone.name) || "").includes("upperarm")) ||
    candidates.find((bone) => (slotForBone(bone.name) || "").includes("hand")) ||
    candidates[0];
  if (!preferred) return null;
  return model.restWorld.get(preferred.name)?.clone() ?? null;
}

function basisMatrix(side: THREE.Vector3 | null, up: THREE.Vector3): THREE.Matrix4 {
  const y = up.clone().normalize();
  let x = side ? side.clone().projectOnPlane(y) : new THREE.Vector3(1, 0, 0).projectOnPlane(y);
  if (x.lengthSq() < 1e-8) {
    x = new THREE.Vector3(0, 0, 1).projectOnPlane(y);
  }
  if (x.lengthSq() < 1e-8) {
    x = new THREE.Vector3(1, 0, 0).projectOnPlane(y);
  }
  x.normalize();
  const z = new THREE.Vector3().crossVectors(x, y).normalize();
  x.crossVectors(y, z).normalize();
  return new THREE.Matrix4().makeBasis(x, y, z);
}

function boneChildren(model: LoadedModel): Map<string, string[]> {
  const map = new Map<string, string[]>();
  for (const bone of model.bones) {
    const parent = model.parentOf.get(bone.name);
    if (!parent) continue;
    const list = map.get(parent);
    if (list) list.push(bone.name);
    else map.set(parent, [bone.name]);
  }
  return map;
}

/** "Hips" of a rig: descends while the node has a single bone child. */
export function pickHips(model: LoadedModel): string | null {
  let current = model.rootBone ?? model.bones[0]?.name ?? null;
  if (!current) return null;
  const children = boneChildren(model);
  const guard = new Set<string>();
  while (current && !guard.has(current)) {
    guard.add(current);
    const kids = children.get(current) ?? [];
    if (kids.length !== 1) break;
    current = kids[0];
  }
  return current;
}

/**
 * Rough classification of the skeleton by geometry/hierarchy. Used to
 * recommend (or warn about the absence of) compatible animations.
 */
export function classifySkeleton(model: LoadedModel): SkeletonKind {
  const bones = model.bones;
  if (bones.length < 6) return "other";
  const hipsName = pickHips(model);
  const hips = hipsName ? model.restWorld.get(hipsName) : undefined;
  if (!hips) return "other";

  let head: THREE.Vector3 | null = null;
  for (const bone of bones) {
    const point = model.restWorld.get(bone.name);
    if (point && (!head || point.y > head.y)) head = point;
  }
  if (!head) return "other";
  const height = hips.distanceTo(head);
  if (height < 1e-6) return "other";

  const up = head.y - hips.y;
  const horizontal = Math.hypot(head.x - hips.x, head.z - hips.z);
  const upright = up > Math.max(horizontal * 0.8, height * 0.35);

  const children = boneChildren(model);
  const leaves = bones.filter((bone) => (children.get(bone.name)?.length ?? 0) === 0);
  const seen = new Set<string>();
  let legs = 0;
  let arms = 0;
  let downChains = 0;

  for (const leafBone of leaves) {
    const chain: string[] = [leafBone.name];
    let current = leafBone.name;
    let branch: string | null = null;
    while (true) {
      const parent = model.parentOf.get(current);
      if (!parent) break;
      const siblings = children.get(parent) ?? [];
      if (siblings.length > 1) {
        branch = parent;
        break;
      }
      current = parent;
      chain.push(current);
    }
    if (!branch) continue;
    const start = chain[chain.length - 1];
    const key = `${branch}>${start}`;
    if (seen.has(key)) continue;
    seen.add(key);
    if (chain.length < 2) continue;
    const startPos = model.restWorld.get(start);
    const endPos = model.restWorld.get(leafBone.name);
    const branchPos = model.restWorld.get(branch);
    if (!startPos || !endPos || !branchPos) continue;
    const down = endPos.y < startPos.y - height * 0.08;
    const lateral =
      Math.abs(endPos.x - startPos.x) > height * 0.15 ||
      Math.abs(endPos.z - startPos.z) > height * 0.15;
    if (down) downChains += 1;
    const attachAboveHips = branchPos.y > hips.y + height * 0.08;
    if (down && !attachAboveHips) legs += 1;
    else if ((down || lateral) && attachAboveHips) arms += 1;
  }

  if (upright && legs >= 2 && arms >= 2) return "humanoid";
  if (!upright && downChains >= 4 && downChains <= 5) return "quadruped";
  if (!upright && legs === 2 && arms === 2) return "bird";
  return "other";
}

interface PositionEntry {
  name: string;
  slot: string | null;
  pos: THREE.Vector3;
  parent: string | null;
  leaf: boolean;
  depth: number;
}

interface SourceEntry {
  name: string;
  slot: string;
  pos: THREE.Vector3;
  depth: number;
  parent: string | null;
}

function parentMapOf(model: LoadedModel): Record<string, string | null> {
  const result: Record<string, string | null> = {};
  for (const bone of model.bones) {
    result[bone.name] = model.parentOf.get(bone.name) ?? null;
  }
  return result;
}

function slotsOf(model: LoadedModel): Record<string, string | null> {
  return classifyBoneNames(
    model.bones.map((bone) => bone.name),
    parentMapOf(model)
  );
}

function boneDepth(model: LoadedModel, name: string): number {
  let depth = 0;
  let parent = model.parentOf.get(name) ?? null;
  const seen = new Set<string>();
  while (parent && !seen.has(parent)) {
    seen.add(parent);
    depth += 1;
    parent = model.parentOf.get(parent) ?? null;
  }
  return depth;
}

function slotPriority(slot: string | null): number {
  if (!slot) return 9;
  if (slot === "hips") return 0;
  if (slot.startsWith("spine")) return 1;
  if (slot === "neck" || slot === "head") return 2;
  if (slot.endsWith("_upperarm") || slot.endsWith("_upleg") || slot.endsWith("_shoulder")) return 3;
  if (slot.endsWith("_forearm") || slot.endsWith("_leg")) return 4;
  if (slot.endsWith("_hand") || slot.endsWith("_foot")) return 5;
  if (slot.endsWith("_toe")) return 6;
  if (FINGER_SLOT_RE.test(slot)) return 7;
  if (slot.endsWith("_eye")) return 8;
  return 6;
}

/**
 * Auto-mapping by rest position + hierarchy. Matches semantic bones
 * from the source (pelvis/spine/upperarm...) with generic bones of the target (bone_N),
 * keeping parent→child and left/right side consistency. When `base` is given,
 * it fills only the bones that are still missing.
 */
export function mapBonesByPosition(
  source: LoadedModel,
  target: LoadedModel,
  base: Record<string, string> = {}
): Record<string, string> {
  const mapping: Record<string, string> = { ...base };

  const sourceHipsName =
    source.bones.find((bone) => slotForBone(bone.name) === "hips")?.name ??
    source.rootBone;
  const targetHipsName = pickHips(target);
  const sourceHips = sourceHipsName ? source.restWorld.get(sourceHipsName) : undefined;
  const targetHips = targetHipsName ? target.restWorld.get(targetHipsName) : undefined;
  if (!sourceHips || !targetHips) return mapping;

  const sourceSlots = slotsOf(source);
  const targetSlots = slotsOf(target);

  let sourceHead: THREE.Vector3 | null = null;
  for (const bone of source.bones) {
    if (sourceSlots[bone.name] !== "head") continue;
    sourceHead = source.restWorld.get(bone.name) ?? null;
    break;
  }
  if (!sourceHead) {
    for (const bone of source.bones) {
      const point = source.restWorld.get(bone.name);
      if (point && (!sourceHead || point.y > sourceHead.y)) sourceHead = point;
    }
  }
  let targetHead: THREE.Vector3 | null = null;
  for (const bone of target.bones) {
    const point = target.restWorld.get(bone.name);
    if (point && (!targetHead || point.y > targetHead.y)) targetHead = point;
  }
  if (!sourceHead || !targetHead) return mapping;

  const sourceScale = Math.max(sourceHips.distanceTo(sourceHead), 1e-6);
  const targetScale = Math.max(targetHips.distanceTo(targetHead), 1e-6);

  const leftBone = source.bones.find((bone) => {
    const slot = sourceSlots[bone.name];
    return !!slot && slot.startsWith("left_");
  });
  const leftPos = leftBone ? source.restWorld.get(leftBone.name) : undefined;
  const leftSign = leftPos ? Math.sign(leftPos.x - sourceHips.x) || 1 : 1;

  const targetChildren = boneChildren(target);
  const targetEntries: PositionEntry[] = [];
  for (const bone of target.bones) {
    if (isHelperBone(bone.name)) continue;
    const point = target.restWorld.get(bone.name);
    if (!point) continue;
    targetEntries.push({
      name: bone.name,
      slot: targetSlots[bone.name] ?? null,
      pos: point.clone().sub(targetHips).divideScalar(targetScale),
      parent: target.parentOf.get(bone.name) ?? null,
      leaf: (targetChildren.get(bone.name)?.length ?? 0) === 0,
      depth: boneDepth(target, bone.name),
    });
  }

  const sourceHasHead = source.bones.some(
    (bone) => sourceSlots[bone.name] === "head" && !isLeafBone(bone.name)
  );
  const reserveHead = sourceHasHead ? target.bones.find((bone) => targetSlots[bone.name] === "head")?.name ?? null : null;

  const sourceEntries: SourceEntry[] = [];
  for (const bone of source.bones) {
    if (isLeafBone(bone.name) || isHelperBone(bone.name)) continue;
    const slot = sourceSlots[bone.name];
    const point = source.restWorld.get(bone.name);
    if (!slot || !point) continue;
    sourceEntries.push({
      name: bone.name,
      slot,
      pos: point.clone().sub(sourceHips).divideScalar(sourceScale),
      depth: boneDepth(source, bone.name),
      parent: source.parentOf.get(bone.name) ?? null,
    });
  }
  sourceEntries.sort(
    (a, b) => a.depth - b.depth || slotPriority(a.slot) - slotPriority(b.slot)
  );

  const used = new Set<string>(Object.values(mapping));
  for (const entry of sourceEntries) {
    if (mapping[entry.name]) continue;
    let candidates = targetEntries.filter((candidate) => !used.has(candidate.name));
    if (entry.slot.startsWith("left_")) {
      candidates = candidates.filter(
        (candidate) => Math.sign(candidate.pos.x) === leftSign
      );
    } else if (entry.slot.startsWith("right_")) {
      candidates = candidates.filter(
        (candidate) => Math.sign(candidate.pos.x) === -leftSign
      );
    }
    if (reserveHead) {
      if (entry.slot === "head") {
        const preferred = candidates.filter((candidate) => candidate.name === reserveHead);
        if (preferred.length > 0) {
          mapping[entry.name] = reserveHead;
          used.add(reserveHead);
          continue;
        }
      } else {
        const withoutHead = candidates.filter((candidate) => candidate.name !== reserveHead);
        if (withoutHead.length === 0) continue;
        candidates = withoutHead;
      }
    }
    const mappedParent = entry.parent ? mapping[entry.parent] : undefined;
    if (mappedParent) {
      const strict = candidates.filter((candidate) => candidate.parent === mappedParent);
      if (strict.length > 0) candidates = strict;
    }
    const nonLeaf = candidates.filter((candidate) => !candidate.leaf);
    if (nonLeaf.length > 0) candidates = nonLeaf;
    if (candidates.length === 0) continue;
    let best: PositionEntry | null = null;
    let bestDistance = Infinity;
    for (const candidate of candidates) {
      let distance = entry.pos.distanceTo(candidate.pos);
      if (candidate.slot && candidate.slot !== entry.slot) distance += 0.35;
      if (distance < bestDistance) {
        bestDistance = distance;
        best = candidate;
      }
    }
    if (best) {
      mapping[entry.name] = best.name;
      used.add(best.name);
    }
  }

  return Object.keys(mapping).length >= 4 || Object.keys(base).length > 0 ? mapping : {};
}

function fingerChains(model: LoadedModel, handName: string): string[][] {
  const children = boneChildren(model);
  const chains: string[][] = [];
  for (const child of children.get(handName) || []) {
    if (!model.bones.some((bone) => bone.name === child) || isHelperBone(child)) continue;
    const chain: string[] = [];
    let current: string | null = child;
    const guard = new Set<string>();
    while (current && !guard.has(current) && !isHelperBone(current)) {
      guard.add(current);
      if (isLeafBone(current)) break;
      chain.push(current);
      const kids: string[] = (children.get(current) || []).filter((kid: string) => !isHelperBone(kid));
      const nonLeaf: string[] = kids.filter((kid: string) => !isLeafBone(kid));
      if (nonLeaf.length === 1) current = nonLeaf[0];
      else if (kids.length === 1) current = kids[0];
      else current = null;
    }
    if (chain.length > 0) chains.push(chain);
  }
  return chains;
}

function fingerHint(slots: Record<string, string | null>, chain: string[]): string | null {
  for (const name of chain) {
    const slot = slots[name] || slotForBone(name);
    const match = slot ? FINGER_SLOT_RE.exec(slot) : null;
    if (match) return `${match[1]}_${match[2]}`;
  }
  return null;
}

export function mapFingersByPosition(
  source: LoadedModel,
  target: LoadedModel,
  base: Record<string, string>
): Record<string, string> {
  const result = { ...base };
  const used = new Set(Object.values(result));
  const sourceSlots = slotsOf(source);
  const targetSlots = slotsOf(target);
  for (const side of ["left", "right"] as const) {
    const sourceHand = source.bones.find(
      (bone) => sourceSlots[bone.name] === `${side}_hand` && !isLeafBone(bone.name)
    )?.name;
    const targetHand = sourceHand ? result[sourceHand] : undefined;
    if (!sourceHand || !targetHand) continue;
    const sourceHandPos = source.restWorld.get(sourceHand);
    const targetHandPos = target.restWorld.get(targetHand);
    if (!sourceHandPos || !targetHandPos) continue;
    const sourceChains = fingerChains(source, sourceHand);
    const targetChains = fingerChains(target, targetHand);
    if (sourceChains.length === 0 || targetChains.length === 0) continue;
    const descriptor = (model: LoadedModel, handPos: THREE.Vector3, chain: string[]) => {
      const firstPos = model.restWorld.get(chain[0])?.clone().sub(handPos) || new THREE.Vector3();
      const lastPos = model.restWorld.get(chain[chain.length - 1])?.clone().sub(handPos) || new THREE.Vector3();
      let length = 0;
      for (let index = 0; index + 1 < chain.length; index++) {
        const a = model.restWorld.get(chain[index]);
        const b = model.restWorld.get(chain[index + 1]);
        if (a && b) length += a.distanceTo(b);
      }
      return { first: firstPos, last: lastPos, length };
    };
    const sourceDesc = sourceChains.map((chain) => descriptor(source, sourceHandPos, chain));
    const targetDesc = targetChains.map((chain) => descriptor(target, targetHandPos, chain));
    const sourceExtent = Math.max(1e-6, ...sourceDesc.map((item) => Math.max(item.first.length(), item.last.length(), item.length)));
    const targetExtent = Math.max(1e-6, ...targetDesc.map((item) => Math.max(item.first.length(), item.last.length(), item.length)));
    const sourceHints = sourceChains.map((chain) => fingerHint(sourceSlots, chain));
    const targetHints = targetChains.map((chain) => fingerHint(targetSlots, chain));
    const pairs: Array<[number, number]> = [];
    const sourceTaken = new Set<number>();
    const targetTaken = new Set<number>();
    sourceHints.forEach((hint, sourceIndex) => {
      if (!hint) return;
      const targetIndex = targetHints.findIndex((item, index) => item === hint && !targetTaken.has(index));
      if (targetIndex >= 0) {
        pairs.push([sourceIndex, targetIndex]);
        sourceTaken.add(sourceIndex);
        targetTaken.add(targetIndex);
      }
    });
    const remaining: Array<[number, number, number]> = [];
    sourceDesc.forEach((sourceItem, sourceIndex) => {
      if (sourceTaken.has(sourceIndex)) return;
      targetDesc.forEach((targetItem, targetIndex) => {
        if (targetTaken.has(targetIndex)) return;
        const sourceFirst = sourceItem.first.clone().divideScalar(sourceExtent);
        const sourceLast = sourceItem.last.clone().divideScalar(sourceExtent);
        const targetFirst = targetItem.first.clone().divideScalar(targetExtent);
        const targetLast = targetItem.last.clone().divideScalar(targetExtent);
        remaining.push([sourceFirst.distanceTo(targetFirst) + sourceLast.distanceTo(targetLast), sourceIndex, targetIndex]);
      });
    });
    remaining.sort((a, b) => a[0] - b[0]);
    for (const [, sourceIndex, targetIndex] of remaining) {
      if (sourceTaken.has(sourceIndex) || targetTaken.has(targetIndex)) continue;
      pairs.push([sourceIndex, targetIndex]);
      sourceTaken.add(sourceIndex);
      targetTaken.add(targetIndex);
    }
    for (const [sourceIndex, targetIndex] of pairs) {
      const sourceChain = sourceChains[sourceIndex];
      const targetChain = targetChains[targetIndex];
      for (let index = 0; index < Math.min(sourceChain.length, targetChain.length); index++) {
        const sourceName = sourceChain[index];
        const targetName = targetChain[index];
        if (result[sourceName] || used.has(targetName)) continue;
        result[sourceName] = targetName;
        used.add(targetName);
      }
    }
  }
  return result;
}

/** Shape meshes arrive without normals and without material: without this the
 * glTF default template (metalness=1) looks black/hollow in three.js. */
function prepareMeshes(root: THREE.Object3D) {
  root.traverse((object) => {
    const mesh = object as THREE.Mesh;
    if (!mesh.isMesh || !mesh.geometry) return;

    if (!mesh.geometry.attributes.normal) {
      mesh.geometry.computeVertexNormals();
    }

    const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const material of materials) {
      const standard = material as THREE.MeshStandardMaterial | undefined;
      if (!standard || standard.map) continue;
      if (standard.metalness !== undefined) {
        standard.metalness = 0;
        standard.roughness = 0.9;
        standard.side = THREE.DoubleSide;
        standard.needsUpdate = true;
      }
    }
  });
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

  prepareMeshes(root);

  const namedObjects = new Map<string, THREE.Object3D>();
  root.traverse((object) => {
    if (object.name && !namedObjects.has(object.name)) namedObjects.set(object.name, object);
  });

  const bones: THREE.Bone[] = [];
  root.traverse((object) => {
    const bone = object as THREE.Bone;
    if (bone.isBone) bones.push(bone);
  });

  const restQuat = new Map<string, THREE.Quaternion>();
  const restPos = new Map<string, THREE.Vector3>();
  const restScale = new Map<string, THREE.Vector3>();
  const restWorld = new Map<string, THREE.Vector3>();
  const parentOf = new Map<string, string | null>();
  root.updateMatrixWorld(true);

  for (const [name, object] of namedObjects) {
    restQuat.set(name, object.quaternion.clone());
    restPos.set(name, object.position.clone());
    const point = new THREE.Vector3();
    object.getWorldPosition(point);
    restWorld.set(name, point);
    parentOf.set(name, null);
  }
  for (const bone of bones) {
    restQuat.set(bone.name, bone.quaternion.clone());
    restPos.set(bone.name, bone.position.clone());
    restScale.set(bone.name, bone.scale.clone());
    let parent = bone.parent;
    while (parent && !(parent as THREE.Bone).isBone) parent = parent.parent;
    parentOf.set(bone.name, parent ? parent.name : null);
    const point = new THREE.Vector3();
    bone.getWorldPosition(point);
    restWorld.set(bone.name, point);
  }

  const trackNodeSet = new Set<string>();
  for (const clip of animations) {
    for (const track of clip.tracks) {
      const { node } = parseTrackName(track.name);
      if (node) trackNodeSet.add(node);
    }
  }
  const rootBone =
    bones.find((bone) => !bone.parent || !(bone.parent as THREE.Bone).isBone)?.name ??
    bones[0]?.name ??
    null;
  const rootBoneObject = rootBone ? bones.find((bone) => bone.name === rootBone) ?? null : null;
  const rootParent = rootBoneObject?.parent ?? null;
  const rootParentMatrix = rootParent
    ? rootParent.matrixWorld.clone()
    : new THREE.Matrix4();
  const rootParentQuat = new THREE.Quaternion();
  if (rootParent) rootParent.getWorldQuaternion(rootParentQuat);
  else rootParentQuat.identity();

  const model: LoadedModel = {
    root,
    animations,
    bones,
    restQuat,
    restPos,
    restScale,
    restWorld,
    parentOf,
    rootBone,
    rootParentMatrix,
    rootParentQuat,
    kind: "other",
    trackNodes: Array.from(trackNodeSet),
  };
  model.kind = classifySkeleton(model);
  return model;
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
  targetRest: THREE.Vector3 | undefined,
  scale = 1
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
    out[i] = tx + (values[i] - sx) * scale;
    out[i + 1] = ty + (values[i + 1] - sy) * scale;
    out[i + 2] = tz + (values[i + 2] - sz) * scale;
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
  targetKind: null,
  targetBones: [],
  sourceBones: [],
  targetBoneInfo: [],
  sourceBoneInfo: [],
  sourceMoments: [],
  mapping: {},
  mappingIssues: [],
  mappingSource: null,
  mappedBones: 0,
  usableClips: 0,
  clips: [],
  selectedClips: [],
  activeClip: null,
  selectedSourceBone: null,
  selectedTargetBone: null,
  targetAdjust: defaultModelAdjust(),
  sourceAdjust: defaultModelAdjust(),
  showSourceGhost: true,
  showTargetSkeleton: true,
  showMappingLines: true,
  ghostVersion: 0,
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
  private highlightedBone: string | null = null;
  private highlightedSourceBone: string | null = null;
  private highlightMesh: THREE.Mesh | null = null;
  private sourceHighlightMesh: THREE.Mesh | null = null;
  private highlightRadius = 0.02;
  private sourceGhostRoot: THREE.Object3D | null = null;
  private sourceGhostHelper: THREE.SkeletonHelper | null = null;
  private mappingLines: THREE.LineSegments | null = null;
  private mappingLinePositions: Float32Array = new Float32Array(0);

  constructor() {
    ensureStageLights(this.scene);
    const grid = new THREE.GridHelper(10, 20, 0x2a3142, 0x171d2a);
    grid.position.y = -0.001;
    grid.userData.stageGrid = true;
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
    if (this.highlightedBone || this.highlightedSourceBone) this.updateHighlightPosition();
    this.updateMappingLines();
  }

  async loadTarget(url: string, filename: string) {
    const seq = ++this.targetSeq;
    this.patch({ status: "loading", message: t("Loading rig: {filename}…", { filename }), error: null });
    try {
      const model = await loadModel(url, filename);
      if (seq !== this.targetSeq) return;
      this.targetModel = model;
      const targetInfo = buildBoneInfo(model, false);
      const targetBones = targetInfo.map((bone) => bone.name);
      const sourceInfo = this.sourceModel
        ? buildBoneInfo(this.sourceModel, true)
        : this.state.sourceBoneInfo;
      const sourceBones = sourceInfo.map((bone) => bone.name);

      let mapping: Record<string, string> = {};
      let mappingSource: MappingSource | null = null;
      if (this.sourceModel) {
        mapping = autoMapBones(
          sourceBones,
          targetBones,
          parentMapOf(this.sourceModel),
          parentMapOf(model)
        );
        const namedCount = Object.keys(mapping).length;
        mappingSource = namedCount > 0 ? "name" : null;
        mapping = mapBonesByPosition(this.sourceModel, model, mapping);
        mapping = mapFingersByPosition(this.sourceModel, model, mapping);
        const totalCount = Object.keys(mapping).length;
        if (totalCount > namedCount) {
          mappingSource = namedCount > 0 ? "hybrid" : "position";
        }
        mapping = this.withRootMapping(mapping, this.sourceModel, model);
        mapping = normalizeMapping(mapping, sourceBones, targetBones);
        if (Object.keys(mapping).length > 0 && !mappingSource) mappingSource = "manual";
      }

      const targetClipKeys = model.animations.map((clip) => `target:${clip.name}`);
      const selectedClips = Array.from(
        new Set([
          ...this.state.selectedClips.filter((key) => key.startsWith("source:")),
          ...targetClipKeys,
        ])
      );
      const activeClip =
        this.state.activeClip && selectedClips.includes(this.state.activeClip)
          ? this.state.activeClip
          : targetClipKeys[0] ?? selectedClips[0] ?? null;
      this.patch({
        targetUrl: url,
        targetName: filename,
        targetKind: model.kind,
        targetBones,
        targetBoneInfo: targetInfo,
        sourceBoneInfo: sourceInfo,
        mapping,
        mappingSource: Object.keys(mapping).length > 0 ? mappingSource : null,
        mappingIssues: validateMapping(mapping, sourceBones, targetBones, sourceInfo),
        selectedClips,
        activeClip,
        selectedTargetBone:
          this.state.selectedTargetBone && targetBones.includes(this.state.selectedTargetBone)
            ? this.state.selectedTargetBone
            : null,
        selectedSourceBone:
          this.state.selectedSourceBone && sourceBones.includes(this.state.selectedSourceBone)
            ? this.state.selectedSourceBone
            : null,
      });
      this.rebuild();
      if (this.sourceModel) this.autoAlignSource();
      this.patch({ status: "ready", message: null });
    } catch (error) {
      this.patch({
        status: "error",
        message: null,
        error: t("Failed to load the rig: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
      });
    }
  }

  async loadSource(
    url: string,
    filename: string,
    meta: { kind?: "upload" | "catalog"; rig?: string | null; key?: string | null } = {}
  ) {
    const seq = ++this.sourceSeq;
    this.patch({ status: "loading", message: t("Loading animation: {filename}…", { filename }), error: null });
    try {
      const model = await loadModel(url, filename);
      if (seq !== this.sourceSeq) return;
      this.sourceModel = model;
      const sourceInfo = buildBoneInfo(model, true);
      const sourceBones = sourceInfo.map((bone) => bone.name);
      const targetBones = this.state.targetBones;

      let mapping: Record<string, string> = {};
      let mappingSource: MappingSource | null = null;
      if (this.state.mappingSource === "manual") {
        mapping = normalizeMapping(this.state.mapping, sourceBones, targetBones);
        if (Object.keys(mapping).length > 0) mappingSource = "manual";
      }
      if (Object.keys(mapping).length === 0) {
        mapping = autoMapBones(
          sourceBones,
          targetBones,
          parentMapOf(model),
          this.targetModel ? parentMapOf(this.targetModel) : {}
        );
        const namedCount = Object.keys(mapping).length;
        mappingSource = namedCount > 0 ? "name" : null;
        if (this.targetModel) {
          mapping = mapBonesByPosition(model, this.targetModel, mapping);
          mapping = mapFingersByPosition(model, this.targetModel, mapping);
          if (Object.keys(mapping).length > namedCount) {
            mappingSource = namedCount > 0 ? "hybrid" : "position";
          }
        }
      }
      mapping = this.withRootMapping(mapping, model, this.targetModel);
      mapping = normalizeMapping(mapping, sourceBones, targetBones);
      if (Object.keys(mapping).length > 0 && !mappingSource) mappingSource = "manual";

      const sourceClips = model.animations.map((clip) => `source:${clip.name}`);
      const selectedClips = Array.from(
        new Set([
          ...this.state.selectedClips.filter((key) => key.startsWith("target:")),
          ...sourceClips.slice(0, 1),
        ])
      );
      const activeClip =
        this.state.activeClip && selectedClips.includes(this.state.activeClip)
          ? this.state.activeClip
          : sourceClips[0] ?? selectedClips[0] ?? null;
      this.patch({
        sourceUrl: url,
        sourceName: filename,
        sourceKind: meta.kind ?? "upload",
        sourceRig: meta.rig ?? null,
        catalogKey: meta.key ?? null,
        sourceBones,
        sourceBoneInfo: sourceInfo,
        sourceMoments: model.animations.map((clip) => clip.name),
        mapping,
        mappingSource: Object.keys(mapping).length > 0 ? mappingSource : null,
        mappingIssues: validateMapping(mapping, sourceBones, targetBones, sourceInfo),
        selectedClips,
        activeClip,
        selectedSourceBone:
          this.state.selectedSourceBone && sourceBones.includes(this.state.selectedSourceBone)
            ? this.state.selectedSourceBone
            : null,
      });
      this.rebuildGhost();
      this.rebuild();
      if (this.targetModel && this.sourceAlignIsDefault()) this.autoAlignSource();
      this.patch({ status: "ready", message: null });
    } catch (error) {
      this.patch({
        status: "error",
        message: null,
        error: t("Failed to load the animation: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
      });
    }
  }

  /** Loads a clip from the static catalog (Mesh2Motion) as source. */
  async loadCatalogClip(clip: { id: string; name: string; rig: string; url: string }) {
    await this.loadSource(clip.url, clip.name, {
      kind: "catalog",
      rig: clip.rig,
      key: clip.id,
    });
  }

  clearTarget() {
    this.targetModel = null;
    this.highlightTargetBone(null);
    this.patch({
      targetUrl: null,
      targetName: null,
      targetKind: null,
      targetBones: [],
      targetBoneInfo: [],
      mapping: {},
      mappingIssues: [],
      mappingSource: null,
      mappedBones: 0,
      usableClips: 0,
      clips: [],
      duration: 0,
      activeClip: null,
      selectedTargetBone: null,
      targetAdjust: defaultModelAdjust(),
    });
    this.disposePreview();
  }

  clearSource() {
    this.sourceModel = null;
    this.highlightSourceBone(null);
    this.disposeGhost();
    this.patch({
      sourceUrl: null,
      sourceName: null,
      sourceKind: null,
      sourceRig: null,
      catalogKey: null,
      sourceBones: [],
      sourceBoneInfo: [],
      sourceMoments: [],
      mapping: {},
      mappingIssues: [],
      mappingSource: null,
      selectedSourceBone: null,
      selectedClips: this.state.selectedClips.filter((key) => key.startsWith("target:")),
    });
    this.rebuild();
  }

  setMapping(sourceBone: string, targetBone: string) {
    if (!sourceBone || !this.state.sourceBones.includes(sourceBone)) return;
    if (targetBone && !this.state.targetBones.includes(targetBone)) return;
    const mapping = { ...this.state.mapping };
    if (targetBone) {
      for (const [otherSource, otherTarget] of Object.entries(mapping)) {
        if (otherTarget === targetBone && otherSource !== sourceBone) delete mapping[otherSource];
      }
      mapping[sourceBone] = targetBone;
    } else {
      delete mapping[sourceBone];
    }
    this.patch({
      mapping,
      mappingSource: "manual",
      selectedSourceBone: sourceBone,
      selectedTargetBone: targetBone || null,
    });
    this.highlightTargetBone(targetBone || null);
    this.highlightSourceBone(sourceBone);
    this.rebuild();
  }

  selectSourceBone(name: string | null) {
    const next = name && this.state.sourceBones.includes(name) ? name : null;
    this.patch({ selectedSourceBone: next });
    this.highlightSourceBone(next);
  }

  selectTargetBone(name: string | null) {
    const next = name && this.state.targetBones.includes(name) ? name : null;
    this.patch({ selectedTargetBone: next });
    this.highlightTargetBone(next);
  }

  setTargetAdjust(patch: Partial<ModelAdjust>) {
    const current = this.state.targetAdjust;
    this.patch({
      targetAdjust: {
        scale: patch.scale ?? current.scale,
        rotation: patch.rotation ?? current.rotation,
        position: patch.position ?? current.position,
      },
    });
    this.rebuild();
  }

  setSourceAdjust(patch: Partial<ModelAdjust>, rebuildGhost = true) {
    const current = this.state.sourceAdjust;
    this.patch({
      sourceAdjust: {
        scale: patch.scale ?? current.scale,
        rotation: patch.rotation ?? current.rotation,
        position: patch.position ?? current.position,
      },
    });
    if (rebuildGhost) this.rebuildGhost();
    else {
      this.updateHighlightPosition();
      this.updateMappingLines();
    }
  }

  private sourceAlignIsDefault(): boolean {
    const adjust = this.state.sourceAdjust;
    return (
      Math.abs(adjust.scale - 1) < 1e-6 &&
      adjust.rotation.every((value) => Math.abs(value) < 1e-6) &&
      adjust.position.every((value) => Math.abs(value) < 1e-6)
    );
  }

  /** Aligns the source skeleton to the target by hips/head/sides (non-destructive). */
  autoAlignSource() {
    if (!this.sourceModel || !this.targetModel) return;
    const sourceHips = landmarkHips(this.sourceModel);
    const sourceHead = landmarkHead(this.sourceModel);
    const rawTargetHips = landmarkHips(this.targetModel);
    const rawTargetHead = landmarkHead(this.targetModel);
    if (!sourceHips || !sourceHead || !rawTargetHips || !rawTargetHead) return;
    const targetHips = adjustPoint(rawTargetHips, this.state.targetAdjust);
    const targetHead = adjustPoint(rawTargetHead, this.state.targetAdjust);
    const sourceUp = sourceHead.clone().sub(sourceHips);
    const targetUp = targetHead.clone().sub(targetHips);
    const sourceHeight = sourceUp.length();
    const targetHeight = targetUp.length();
    if (sourceHeight < 1e-6 || targetHeight < 1e-6) return;

    const sourceLeft = landmarkSide(this.sourceModel, "left");
    const sourceRight = landmarkSide(this.sourceModel, "right");
    const targetLeftRaw = landmarkSide(this.targetModel, "left");
    const targetRightRaw = landmarkSide(this.targetModel, "right");
    const sourceSide = sourceLeft && sourceRight ? sourceLeft.clone().sub(sourceRight) : null;
    const targetLeft = targetLeftRaw ? adjustPoint(targetLeftRaw, this.state.targetAdjust) : null;
    const targetRight = targetRightRaw ? adjustPoint(targetRightRaw, this.state.targetAdjust) : null;
    const targetSide = targetLeft && targetRight ? targetLeft.clone().sub(targetRight) : null;

    const sourceMat = basisMatrix(sourceSide, sourceUp);
    const targetMat = basisMatrix(targetSide, targetUp);
    const rotationMatrix = new THREE.Matrix4().multiplyMatrices(
      targetMat,
      sourceMat.clone().invert()
    );
    const quaternion = new THREE.Quaternion().setFromRotationMatrix(rotationMatrix);
    const scale = targetHeight / sourceHeight;
    const position = targetHips
      .clone()
      .sub(sourceHips.clone().multiplyScalar(scale).applyQuaternion(quaternion));
    const euler = new THREE.Euler().setFromQuaternion(quaternion, "XYZ");
    this.patch({
      sourceAdjust: {
        scale,
        rotation: [
          THREE.MathUtils.radToDeg(euler.x),
          THREE.MathUtils.radToDeg(euler.y),
          THREE.MathUtils.radToDeg(euler.z),
        ],
        position: [position.x, position.y, position.z],
      },
    });
    this.rebuildGhost();
  }

  /** Moves the source ghost so the selected source bone coincides with the target. */
  snapSelectedSourceToTarget(sourceName?: string | null, targetName?: string | null) {
    const source = sourceName ?? this.state.selectedSourceBone;
    const target = targetName ?? this.state.selectedTargetBone;
    if (!source || !target) return;
    const sourcePoint = this.getBoneWorldPosition("source", source);
    const targetPoint = this.getBoneWorldPosition("target", target);
    if (!sourcePoint || !targetPoint) return;
    const delta = targetPoint.sub(sourcePoint);
    const current = this.state.sourceAdjust;
    this.patch({
      sourceAdjust: {
        ...current,
        position: [
          current.position[0] + delta.x,
          current.position[1] + delta.y,
          current.position[2] + delta.z,
        ],
      },
    });
    this.rebuildGhost();
  }

  getSourceGhostRoot(): THREE.Object3D | null {
    return this.sourceGhostRoot;
  }

  setShowMappingLines(show: boolean) {
    this.patch({ showMappingLines: show });
    this.updateMappingLines();
  }

  setShowSourceGhost(show: boolean) {
    this.patch({ showSourceGhost: show });
    this.rebuildGhost();
  }

  setShowTargetSkeleton(show: boolean) {
    this.patch({ showTargetSkeleton: show });
  }

  resetModelAdjust(kind: "target" | "source") {
    if (kind === "target") {
      this.patch({ targetAdjust: defaultModelAdjust() });
      this.rebuild();
    } else {
      this.patch({ sourceAdjust: defaultModelAdjust() });
      this.rebuildGhost();
    }
  }

  private withRootMapping(
    mapping: Record<string, string>,
    source: LoadedModel | null,
    target: LoadedModel | null
  ): Record<string, string> {
    if (!source || !target) return mapping;
    const sourceRoot = pickHips(source) ?? source.rootBone;
    const targetRoot = pickHips(target) ?? target.rootBone;
    if (!sourceRoot || !targetRoot) return mapping;
    if (mapping[sourceRoot]) return mapping;
    if (Object.values(mapping).includes(targetRoot)) return mapping;
    return { ...mapping, [sourceRoot]: targetRoot };
  }

  applyAutoMap() {
    if (!this.sourceModel || !this.targetModel) return;
    let mapping = autoMapBones(
      this.state.sourceBones,
      this.state.targetBones,
      parentMapOf(this.sourceModel),
      parentMapOf(this.targetModel)
    );
    const namedCount = Object.keys(mapping).length;
    let mappingSource: MappingSource | null = namedCount > 0 ? "name" : null;
    mapping = mapBonesByPosition(this.sourceModel, this.targetModel, mapping);
    mapping = mapFingersByPosition(this.sourceModel, this.targetModel, mapping);
    if (Object.keys(mapping).length > namedCount) {
      mappingSource = namedCount > 0 ? "hybrid" : "position";
    }
    mapping = this.withRootMapping(mapping, this.sourceModel, this.targetModel);
    mapping = normalizeMapping(mapping, this.state.sourceBones, this.state.targetBones);
    this.patch({
      mapping,
      mappingIssues: validateMapping(
        mapping,
        this.state.sourceBones,
        this.state.targetBones,
        this.state.sourceBoneInfo
      ),
      mappingSource: Object.keys(mapping).length > 0 ? mappingSource : null,
    });
    this.rebuild();
  }

  /** Forces mapping by position/hierarchy (rigs without semantic names). */
  applyPositionMap() {
    if (!this.sourceModel || !this.targetModel) return;
    let mapping = mapBonesByPosition(this.sourceModel, this.targetModel);
    mapping = mapFingersByPosition(this.sourceModel, this.targetModel, mapping);
    mapping = this.withRootMapping(mapping, this.sourceModel, this.targetModel);
    mapping = normalizeMapping(mapping, this.state.sourceBones, this.state.targetBones);
    this.patch({
      mapping,
      mappingIssues: validateMapping(
        mapping,
        this.state.sourceBones,
        this.state.targetBones,
        this.state.sourceBoneInfo
      ),
      mappingSource: Object.keys(mapping).length > 0 ? "position" : null,
    });
    this.rebuild();
  }

  setMappingPreset(mapping: Record<string, string>) {
    const normalized = normalizeMapping(
      mapping,
      this.state.sourceBones,
      this.state.targetBones
    );
    this.patch({ mapping: normalized, mappingSource: "manual" });
    this.rebuild();
  }

  setMode(mode: RetargetMode) {
    this.patch({ mode });
    this.rebuild();
  }

  setRootMotion(rootMotion: boolean) {
    const mapping = rootMotion
      ? normalizeMapping(
          this.withRootMapping(
            this.state.mapping,
            this.sourceModel,
            this.targetModel
          ),
          this.state.sourceBones,
          this.state.targetBones
        )
      : this.state.mapping;
    this.patch({ rootMotion, mapping });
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
    if (this.state.mode !== "simple") {
      return retargetWorldClip(
        this.sourceModel,
        this.targetModel,
        this.state.mapping,
        sourceClip,
        this.state.rootMotion
      );
    }
    const tracks: THREE.KeyframeTrack[] = [];
    const used = new Set<string>();
    const motionScale = this.rootMotionScale();
    for (const track of sourceClip.tracks) {
      const { node, property } = parseTrackName(track.name);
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
        const sourceParent = this.sourceModel.parentOf.get(node);
        const isSourceRoot =
          node === this.sourceModel.rootBone ||
          sourceParent === null ||
          sourceParent === undefined;
        if (!isSourceRoot) continue;
        const converted = positionTrack(
          track,
          `${targetBone}.position`,
          this.sourceModel.restPos.get(node),
          this.targetModel.restPos.get(targetBone),
          motionScale
        );
        if (converted) {
          tracks.push(converted);
          used.add(key);
        }
      }
    }
    return new THREE.AnimationClip(sourceClip.name, sourceClip.duration, tracks);
  }

  private rootMotionScale(): number {
    if (!this.sourceModel || !this.targetModel) return 1;
    return skeletonHeightRatio(this.sourceModel, this.targetModel);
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
    const mappedBones = new Set(Object.values(this.state.mapping)).size;
    this.patch({
      clips,
      activeClip,
      mappedBones,
      usableClips: this.clipByKey.size,
      mappingIssues: validateMapping(
        this.state.mapping,
        this.state.sourceBones,
        this.state.targetBones
      ),
    });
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

  private disposeGhost() {
    if (this.sourceGhostHelper) {
      this.scene.remove(this.sourceGhostHelper);
      this.sourceGhostHelper.geometry.dispose();
      (this.sourceGhostHelper.material as THREE.Material).dispose();
      this.sourceGhostHelper = null;
    }
    if (this.sourceGhostRoot) {
      this.scene.remove(this.sourceGhostRoot);
      this.sourceGhostRoot = null;
    }
    if (this.sourceHighlightMesh) this.sourceHighlightMesh.visible = false;
  }

  private rebuildGhost() {
    this.disposeGhost();
    if (!this.sourceModel || !this.state.showSourceGhost) {
      this.patch({ ghostVersion: this.state.ghostVersion + 1 });
      return;
    }
    const wrapper = new THREE.Group();
    wrapper.name = "__source_ghost__";
    const ghost = cloneSkeleton(this.sourceModel.root) as THREE.Object3D;
    ghost.traverse((object) => {
      if ((object as THREE.Mesh).isMesh) object.visible = false;
    });
    wrapper.add(ghost);
    applyModelAdjust(wrapper, this.state.sourceAdjust);
    this.scene.add(wrapper);
    this.sourceGhostRoot = wrapper;
    const helper = new THREE.SkeletonHelper(ghost);
    if (helper.bones.length > 0) {
      const material = helper.material as THREE.LineBasicMaterial;
      material.color.setHex(0x22d3ee);
      material.opacity = 0.55;
      material.transparent = true;
      helper.renderOrder = 998;
      this.scene.add(helper);
      this.sourceGhostHelper = helper;
    } else {
      helper.geometry.dispose();
      (helper.material as THREE.Material).dispose();
    }
    this.patch({ ghostVersion: this.state.ghostVersion + 1 });
    this.updateHighlightPosition();
    this.updateMappingLines();
  }

  private updateMappingLines() {
    if (!this.mappingLines) {
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(0), 3));
      const material = new THREE.LineBasicMaterial({
        color: 0xffd166,
        transparent: true,
        opacity: 0.55,
        depthTest: false,
        depthWrite: false,
      });
      const lines = new THREE.LineSegments(geometry, material);
      lines.frustumCulled = false;
      lines.renderOrder = 997;
      lines.visible = false;
      this.scene.add(lines);
      this.mappingLines = lines;
    }
    const lines = this.mappingLines;
    if (
      !this.state.showMappingLines ||
      !this.state.showSourceGhost ||
      !this.sourceGhostRoot ||
      !this.previewRoot
    ) {
      lines.visible = false;
      return;
    }
    const entries = Object.entries(this.state.mapping);
    const needed = entries.length * 6;
    if (needed === 0) {
      lines.visible = false;
      return;
    }
    if (this.mappingLinePositions.length < needed) {
      this.mappingLinePositions = new Float32Array(Math.max(needed, 64));
      lines.geometry.setAttribute(
        "position",
        new THREE.BufferAttribute(this.mappingLinePositions, 3)
      );
    }
    let index = 0;
    for (const [sourceName, targetName] of entries) {
      const sourcePoint = this.getBoneWorldPosition("source", sourceName);
      const targetPoint = this.getBoneWorldPosition("target", targetName);
      if (!sourcePoint || !targetPoint) continue;
      this.mappingLinePositions[index++] = sourcePoint.x;
      this.mappingLinePositions[index++] = sourcePoint.y;
      this.mappingLinePositions[index++] = sourcePoint.z;
      this.mappingLinePositions[index++] = targetPoint.x;
      this.mappingLinePositions[index++] = targetPoint.y;
      this.mappingLinePositions[index++] = targetPoint.z;
    }
    const attribute = lines.geometry.getAttribute("position") as THREE.BufferAttribute;
    attribute.needsUpdate = true;
    lines.geometry.setDrawRange(0, index / 3);
    lines.visible = index > 0;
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
    applyModelAdjust(preview, this.state.targetAdjust);
    this.scene.add(preview);
    this.previewRoot = preview;
    this.patch({ previewVersion: this.state.previewVersion + 1 });
    this.rebuildMixer();
    this.updateHighlightPosition();
  }

  private ensureHighlightMesh(
    current: THREE.Mesh | null,
    color: number
  ): THREE.Mesh {
    if (current) return current;
    const material = new THREE.MeshBasicMaterial({
      color,
      depthTest: false,
      depthWrite: false,
      transparent: true,
      opacity: 0.9,
    });
    const mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), material);
    mesh.renderOrder = 999;
    mesh.visible = false;
    this.scene.add(mesh);
    return mesh;
  }

  /** Marks a target bone in the viewport (makes manual mapping easier). */
  highlightTargetBone(name: string | null) {
    this.highlightedBone = name;
    if (!name) {
      if (this.highlightMesh) this.highlightMesh.visible = false;
      return;
    }
    this.highlightMesh = this.ensureHighlightMesh(this.highlightMesh, 0xff4fd8);
    this.updateHighlightMesh(this.highlightMesh, name, this.previewRoot, this.previewRoot);
  }

  highlightSourceBone(name: string | null) {
    this.highlightedSourceBone = name;
    if (!name) {
      if (this.sourceHighlightMesh) this.sourceHighlightMesh.visible = false;
      return;
    }
    this.sourceHighlightMesh = this.ensureHighlightMesh(this.sourceHighlightMesh, 0x22d3ee);
    this.updateHighlightMesh(
      this.sourceHighlightMesh,
      name,
      this.sourceGhostRoot,
      this.sourceGhostRoot
    );
  }

  private updateHighlightMesh(
    mesh: THREE.Mesh,
    name: string | null,
    root: THREE.Object3D | null,
    referenceRoot: THREE.Object3D | null
  ) {
    if (!name || !root) {
      mesh.visible = false;
      return;
    }
    const bone = root.getObjectByName(name);
    if (!bone) {
      mesh.visible = false;
      return;
    }
    if (referenceRoot) {
      const box = new THREE.Box3().setFromObject(referenceRoot);
      const size = box.getSize(new THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z) || 1;
      this.highlightRadius = Math.max(maxDim * 0.018, 0.005);
    }
    mesh.scale.setScalar(this.highlightRadius);
    const point = new THREE.Vector3();
    bone.getWorldPosition(point);
    mesh.position.copy(point);
    mesh.visible = true;
  }

  private updateHighlightPosition() {
    if (this.highlightMesh) {
      if (!this.highlightedBone || !this.previewRoot) {
        this.highlightMesh.visible = false;
      } else {
        this.updateHighlightMesh(
          this.highlightMesh,
          this.highlightedBone,
          this.previewRoot,
          this.previewRoot
        );
      }
    }
    if (this.sourceHighlightMesh) {
      if (!this.highlightedSourceBone || !this.sourceGhostRoot) {
        this.sourceHighlightMesh.visible = false;
      } else {
        this.updateHighlightMesh(
          this.sourceHighlightMesh,
          this.highlightedSourceBone,
          this.sourceGhostRoot,
          this.sourceGhostRoot
        );
      }
    }
  }

  getBoneWorldPosition(kind: "target" | "source", name: string): THREE.Vector3 | null {
    const root = kind === "target" ? this.previewRoot : this.sourceGhostRoot;
    if (!root) return null;
    const bone = root.getObjectByName(name);
    if (!bone) return null;
    const point = new THREE.Vector3();
    bone.getWorldPosition(point);
    return point;
  }

  async exportGlb(): Promise<Blob> {
    if (!this.targetModel) throw new Error(t("Load a rigged model first"));
    if (this.clipByKey.size === 0) {
      throw new Error(t("Select at least one animation with mapped bones"));
    }
    const clone = cloneSkeleton(this.targetModel.root) as THREE.Object3D;
    applyModelAdjust(clone, this.state.targetAdjust);
    const animations = Array.from(this.clipByKey.values()).map((clip) => clip.clone());
    const exporter = new GLTFExporter();
    const result = await exporter.parseAsync(clone, {
      binary: true,
      onlyVisible: false,
      animations,
    });
    if (!(result instanceof ArrayBuffer)) {
      throw new Error(t("Exporter did not return binary GLB"));
    }
    return new Blob([result], { type: "model/gltf-binary" });
  }
}

export const animationEngine = new AnimationEngine();
