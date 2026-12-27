import * as THREE from "three";
import type { LoadedModel } from "./engine";

const TRACK_PROPERTY_RE = /^(.*)\.(quaternion|position|scale|morphTargetInfluences|morphTargetDictionary)$/;
const IDENTITY_Q = new THREE.Quaternion();

function restFrameQuat(direction: THREE.Vector3): THREE.Quaternion {
  const y = direction.clone().normalize();
  const refs = [
    new THREE.Vector3(0, 0, 1),
    new THREE.Vector3(0, 1, 0),
    new THREE.Vector3(1, 0, 0),
  ];
  const ref = refs.find((item) => Math.abs(y.dot(item)) < 0.9) ?? refs[0];
  const z = ref.clone().sub(y.clone().multiplyScalar(ref.dot(y))).normalize();
  const x = y.clone().cross(z).normalize();
  const basis = new THREE.Matrix4().makeBasis(x, y, z);
  return new THREE.Quaternion().setFromRotationMatrix(basis);
}

function restFrameAlign(
  sourceDir: THREE.Vector3 | null,
  targetDir: THREE.Vector3 | null
): THREE.Quaternion {
  if (!sourceDir || !targetDir) return IDENTITY_Q.clone();
  const sourceFrame = restFrameQuat(sourceDir);
  const targetFrame = restFrameQuat(targetDir);
  return sourceFrame.multiply(targetFrame.invert()).normalize();
}

function motionRoot(model: LoadedModel): string | null {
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

/** Splits node name and property; preserves dots in the bone name (e.g.: Bone.001). */
export function parseTrackName(trackName: string): { node: string; property: string } {
  const match = TRACK_PROPERTY_RE.exec(trackName);
  if (match) return { node: match[1], property: match[2] };
  const dot = trackName.lastIndexOf(".");
  if (dot <= 0) return { node: trackName, property: "" };
  return { node: trackName.slice(0, dot), property: trackName.slice(dot + 1) };
}

interface NodeTracks {
  quaternion?: THREE.KeyframeTrack;
  position?: THREE.KeyframeTrack;
  scale?: THREE.KeyframeTrack;
}

interface PreparedBone {
  sourceName: string;
  targetName: string;
  align: THREE.Quaternion;
  outputRotation: boolean;
}

function indexTracks(clip: THREE.AnimationClip): Map<string, NodeTracks> {
  const result = new Map<string, NodeTracks>();
  for (const track of clip.tracks) {
    const { node, property } = parseTrackName(track.name);
    if (!node) continue;
    if (property !== "quaternion" && property !== "position" && property !== "scale") continue;
    let entry = result.get(node);
    if (!entry) {
      entry = {};
      result.set(node, entry);
    }
    entry[property] = track;
  }
  return result;
}

function collectSampleTimes(
  clip: THREE.AnimationClip,
  tracks: Map<string, NodeTracks>,
  boneNames: Set<string>
): number[] {
  const all: number[] = [];
  for (const [node, entry] of tracks) {
    if (!boneNames.has(node)) continue;
    for (const track of [entry.quaternion, entry.position, entry.scale]) {
      if (!track) continue;
      for (let index = 0; index < track.times.length; index++) all.push(track.times[index]);
    }
  }
  all.sort((a, b) => a - b);
  const times: number[] = [];
  for (const time of all) {
    if (!times.length || Math.abs(time - times[times.length - 1]) > 1e-5) times.push(time);
  }
  if (times.length && clip.duration > times[times.length - 1] + 1e-5) times.push(clip.duration);
  return times;
}

function findKeyframe(times: ArrayLike<number>, time: number): number {
  const count = times.length;
  if (time <= times[0]) return 0;
  if (time >= times[count - 1]) return count - 1;
  let low = 0;
  let high = count - 1;
  while (high - low > 1) {
    const mid = (low + high) >> 1;
    if (times[mid] <= time) low = mid;
    else high = mid;
  }
  return low;
}

const qa = new THREE.Quaternion();
const qb = new THREE.Quaternion();

function sampleQuaternion(
  track: THREE.KeyframeTrack | undefined,
  time: number,
  fallback: THREE.Quaternion | undefined,
  out: THREE.Quaternion
): THREE.Quaternion {
  if (!track || track.times.length === 0 || track.getValueSize() !== 4) {
    return out.copy(fallback ?? IDENTITY_Q);
  }
  const times = track.times;
  const values = track.values;
  const count = times.length;
  const index = findKeyframe(times, time);
  if (index >= count - 1) {
    out.fromArray(values, (count - 1) * 4);
    return out.normalize();
  }
  qa.fromArray(values, index * 4);
  qb.fromArray(values, (index + 1) * 4);
  const span = times[index + 1] - times[index];
  const alpha = span > 1e-8 ? THREE.MathUtils.clamp((time - times[index]) / span, 0, 1) : 0;
  if (alpha <= 0) out.copy(qa);
  else if (alpha >= 1) out.copy(qb);
  else out.copy(qa).slerp(qb, alpha);
  return out.normalize();
}

const va = new THREE.Vector3();
const vb = new THREE.Vector3();

function sampleVector(
  track: THREE.KeyframeTrack | undefined,
  time: number,
  fallback: THREE.Vector3 | undefined,
  out: THREE.Vector3
): THREE.Vector3 {
  if (!track || track.times.length === 0 || track.getValueSize() !== 3) {
    return out.copy(fallback ?? new THREE.Vector3());
  }
  const times = track.times;
  const values = track.values;
  const count = times.length;
  const index = findKeyframe(times, time);
  if (index >= count - 1) {
    out.fromArray(values, (count - 1) * 3);
    return out;
  }
  va.fromArray(values, index * 3);
  vb.fromArray(values, (index + 1) * 3);
  const span = times[index + 1] - times[index];
  const alpha = span > 1e-8 ? THREE.MathUtils.clamp((time - times[index]) / span, 0, 1) : 0;
  return out.copy(va).lerp(vb, alpha);
}

function boneChildren(model: LoadedModel): Map<string, string[]> {
  const children = new Map<string, string[]>();
  for (const bone of model.bones) {
    const parent = model.parentOf.get(bone.name);
    if (!parent) continue;
    const list = children.get(parent);
    if (list) list.push(bone.name);
    else children.set(parent, [bone.name]);
  }
  return children;
}

function orderedBones(model: LoadedModel): string[] {
  const children = boneChildren(model);
  const visited = new Set<string>();
  const order: string[] = [];
  const visit = (name: string) => {
    if (visited.has(name)) return;
    visited.add(name);
    order.push(name);
    for (const child of children.get(name) ?? []) visit(child);
  };
  for (const bone of model.bones) {
    if (!model.parentOf.get(bone.name)) visit(bone.name);
  }
  for (const bone of model.bones) visit(bone.name);
  return order;
}

function globalRestQuats(
  model: LoadedModel,
  order: string[]
): Map<string, THREE.Quaternion> {
  const result = new Map<string, THREE.Quaternion>();
  for (const name of order) {
    const parent = model.parentOf.get(name);
    const base =
      parent && result.has(parent) ? result.get(parent)! : model.rootParentQuat;
    const local = model.restQuat.get(name) ?? IDENTITY_Q;
    result.set(name, base.clone().multiply(local).normalize());
  }
  return result;
}

/** World direction of a bone at rest: towards the continuing child (or the incoming direction). */
function restDirection(
  model: LoadedModel,
  name: string,
  children: Map<string, string[]>
): THREE.Vector3 | null {
  const position = model.restWorld.get(name);
  if (!position) return null;
  const parent = model.parentOf.get(name) ?? null;
  const parentPosition = parent ? model.restWorld.get(parent) : undefined;
  const rawIncoming = parentPosition ? position.clone().sub(parentPosition) : null;
  const incoming =
    rawIncoming && rawIncoming.lengthSq() > 1e-12
      ? rawIncoming.normalize()
      : null;
  let best: THREE.Vector3 | null = null;
  let bestScore = -Infinity;
  for (const child of children.get(name) ?? []) {
    const childPosition = model.restWorld.get(child);
    if (!childPosition) continue;
    const direction = childPosition.clone().sub(position);
    if (direction.lengthSq() < 1e-12) continue;
    direction.normalize();
    const score = incoming ? direction.dot(incoming) : direction.y;
    if (score > bestScore) {
      bestScore = score;
      best = direction;
    }
  }
  if (best) return best;
  return incoming && incoming.lengthSq() > 1e-12 ? incoming : null;
}

/** Scale root motion by skeleton height ratio (same heuristic as the previous root scale). */
export function skeletonHeightRatio(source: LoadedModel, target: LoadedModel): number {
  const height = (model: LoadedModel): number | null => {
    let minY = Infinity;
    let maxY = -Infinity;
    for (const bone of model.bones) {
      const point = model.restWorld.get(bone.name);
      if (!point) continue;
      minY = Math.min(minY, point.y);
      maxY = Math.max(maxY, point.y);
    }
    const value = maxY - minY;
    return Number.isFinite(value) && value > 1e-6 ? value : null;
  };
  const sourceHeight = height(source);
  const targetHeight = height(target);
  if (!sourceHeight || !targetHeight) return 1;
  return targetHeight / sourceHeight;
}

/**
 * World-space clip retargeting: aligns rest directions between source and target,
 * applies the source world-space delta and rebuilds target local bone quaternions
 * through the target hierarchy. Root/hips translation is taken from the source
 * bone mapped to the target root (including root motion on its ancestors).
 */
export function retargetWorldClip(
  source: LoadedModel,
  target: LoadedModel,
  mapping: Record<string, string>,
  clip: THREE.AnimationClip,
  rootMotion: boolean
): THREE.AnimationClip {
  const sourceTracks = indexTracks(clip);
  const sourceBones = new Set(source.bones.map((bone) => bone.name));
  const targetBones = new Set(target.bones.map((bone) => bone.name));
  const times = collectSampleTimes(clip, sourceTracks, sourceBones);
  if (times.length === 0) return new THREE.AnimationClip(clip.name, clip.duration, []);

  const sourceOrder = orderedBones(source);
  const targetOrder = orderedBones(target);
  const sourceChildren = boneChildren(source);
  const targetChildren = boneChildren(target);
  const sourceRestGlobal = globalRestQuats(source, sourceOrder);
  const targetRestGlobal = globalRestQuats(target, targetOrder);

  const prepared: PreparedBone[] = [];
  const usedTargets = new Set<string>();
  for (const [sourceName, targetName] of Object.entries(mapping)) {
    if (!sourceBones.has(sourceName) || !targetBones.has(targetName)) continue;
    if (usedTargets.has(targetName)) continue;
    usedTargets.add(targetName);
    const sourceDir = restDirection(source, sourceName, sourceChildren);
    const targetDir = restDirection(target, targetName, targetChildren);
    const align = restFrameAlign(sourceDir, targetDir);
    const outputRotation = Boolean(sourceTracks.get(sourceName)?.quaternion);
    prepared.push({ sourceName, targetName, align, outputRotation });
  }
  if (prepared.length === 0) return new THREE.AnimationClip(clip.name, clip.duration, []);

  let motionSource: string | null = null;
  const targetRoot = motionRoot(target);
  if (targetRoot) {
    for (const item of prepared) {
      if (item.targetName === targetRoot) {
        motionSource = item.sourceName;
        break;
      }
    }
  }
  const actualMotionSource = motionSource;
  const targetRootRestPos = targetRoot ? target.restPos.get(targetRoot)?.clone() ?? new THREE.Vector3() : null;
  const targetMotionParent = targetRoot ? target.parentOf.get(targetRoot) ?? null : null;
  const targetMotionParentRest = targetMotionParent
    ? targetRestGlobal.get(targetMotionParent) ?? target.rootParentQuat.clone()
    : target.rootParentQuat.clone();
  const targetRootParentInvRot = new THREE.Matrix3().setFromMatrix4(
    new THREE.Matrix4().makeRotationFromQuaternion(targetMotionParentRest.clone().invert())
  );
  const motionScale = skeletonHeightRatio(source, target);

  const sourcePoseGlobals = new Map<string, THREE.Quaternion>();
  const sourceMatrices = new Map<string, THREE.Matrix4>();
  const desiredTarget = new Map<string, THREE.Quaternion>();
  const targetPoseGlobals = new Map<string, THREE.Quaternion>();
  const targetLocal = new Map<string, THREE.Quaternion>();

  const quaternionValues = new Map<string, Float32Array>();
  const previousQuats = new Map<string, THREE.Quaternion>();
  for (const item of prepared) {
    if (item.outputRotation) {
      quaternionValues.set(item.targetName, new Float32Array(times.length * 4));
    }
  }
  const positionValues = new Float32Array(
    actualMotionSource && targetRoot && rootMotion ? times.length * 3 : 0
  );

  const localPos = new THREE.Vector3();
  const localScale = new THREE.Vector3();
  const localQuat = new THREE.Quaternion();
  const worldMatrix = new THREE.Matrix4();
  const parentMatrix = new THREE.Matrix4();
  const worldPos = new THREE.Vector3();
  const restPos = new THREE.Vector3();

  const computeTargetGlobal = (name: string): THREE.Quaternion => {
    const cached = targetPoseGlobals.get(name);
    if (cached) return cached;
    const parent = target.parentOf.get(name) ?? null;
    const parentGlobal = parent
      ? computeTargetGlobal(parent)
      : target.rootParentQuat.clone();
    let local: THREE.Quaternion;
    if (desiredTarget.has(name)) {
      local = parentGlobal.clone().invert().multiply(desiredTarget.get(name)!);
      targetLocal.set(name, local.clone());
    } else {
      local = target.restQuat.get(name) ?? IDENTITY_Q;
    }
    const global = parentGlobal.clone().multiply(local).normalize();
    targetPoseGlobals.set(name, global);
    return global;
  };

  for (let index = 0; index < times.length; index++) {
    const time = times[index];
    sourcePoseGlobals.clear();
    sourceMatrices.clear();

    for (const name of sourceOrder) {
      const tracks = sourceTracks.get(name);
      const restQuat = source.restQuat.get(name) ?? IDENTITY_Q;
      const restPosition = source.restPos.get(name) ?? new THREE.Vector3();
      const restScale = source.restScale.get(name) ?? new THREE.Vector3(1, 1, 1);
      sampleQuaternion(tracks?.quaternion, time, restQuat, localQuat);
      sampleVector(tracks?.position, time, restPosition, localPos);
      sampleVector(tracks?.scale, time, restScale, localScale);
      const parent = source.parentOf.get(name) ?? null;
      const parentQ = parent
        ? sourcePoseGlobals.get(parent) ?? IDENTITY_Q
        : source.rootParentQuat;
      sourcePoseGlobals.set(name, parentQ.clone().multiply(localQuat).normalize());

      if (actualMotionSource) {
        worldMatrix.compose(localPos, localQuat, localScale);
        if (parent && sourceMatrices.has(parent)) {
          parentMatrix.copy(sourceMatrices.get(parent)!);
        } else {
          parentMatrix.copy(source.rootParentMatrix);
        }
        sourceMatrices.set(name, parentMatrix.clone().multiply(worldMatrix));
      }
    }

    desiredTarget.clear();
    for (const item of prepared) {
      if (!item.outputRotation) continue;
      const sourcePose = sourcePoseGlobals.get(item.sourceName);
      const sourceRest = sourceRestGlobal.get(item.sourceName);
      const targetRest = targetRestGlobal.get(item.targetName);
      if (!sourcePose || !sourceRest || !targetRest) continue;
      const delta = sourcePose.clone().multiply(sourceRest.clone().invert());
      const desired = delta.multiply(item.align).multiply(targetRest).normalize();
      desiredTarget.set(item.targetName, desired);
    }

    targetPoseGlobals.clear();
    targetLocal.clear();
    for (const item of prepared) {
      if (!item.outputRotation) continue;
      computeTargetGlobal(item.targetName);
      const value = targetLocal.get(item.targetName);
      if (!value) continue;
      const quaternion = value.clone().normalize();
      const previous = previousQuats.get(item.targetName);
      if (previous && previous.dot(quaternion) < 0) {
        quaternion.set(-quaternion.x, -quaternion.y, -quaternion.z, -quaternion.w);
      }
      previousQuats.set(item.targetName, quaternion);
      const target = quaternionValues.get(item.targetName)!;
      target[index * 4] = quaternion.x;
      target[index * 4 + 1] = quaternion.y;
      target[index * 4 + 2] = quaternion.z;
      target[index * 4 + 3] = quaternion.w;
    }

    if (actualMotionSource && targetRoot && targetRootRestPos && rootMotion) {
      const matrix = sourceMatrices.get(actualMotionSource);
      if (matrix) {
        worldPos.setFromMatrixPosition(matrix);
        const sourceRestWorld = source.restWorld.get(actualMotionSource);
        if (sourceRestWorld) {
          restPos.copy(sourceRestWorld);
          worldPos.sub(restPos).multiplyScalar(motionScale).applyMatrix3(targetRootParentInvRot);
          const targetPos = targetRootRestPos.clone().add(worldPos);
          positionValues[index * 3] = targetPos.x;
          positionValues[index * 3 + 1] = targetPos.y;
          positionValues[index * 3 + 2] = targetPos.z;
        }
      }
    }
  }

  const tracks: THREE.KeyframeTrack[] = [];
  const timeArray = Array.from(times);
  for (const item of prepared) {
    if (!item.outputRotation) continue;
    const values = quaternionValues.get(item.targetName);
    if (!values) continue;
    tracks.push(new THREE.QuaternionKeyframeTrack(`${item.targetName}.quaternion`, timeArray, values));
  }
  if (actualMotionSource && targetRoot && rootMotion && positionValues.length > 0) {
    tracks.push(new THREE.VectorKeyframeTrack(`${targetRoot}.position`, timeArray, positionValues));
  }
  return new THREE.AnimationClip(clip.name, clip.duration, tracks);
}
