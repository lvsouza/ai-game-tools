import * as THREE from "three";

/** Minimum component change for a track to count as animated (constant export noise is ~1e-7). */
const MOVING_EPSILON = 1e-4;

function trackNodeName(track: THREE.KeyframeTrack): string {
  return THREE.PropertyBinding.parseTrackName(track.name).nodeName || "";
}

function trackMoves(track: THREE.KeyframeTrack): boolean {
  const size = track.getValueSize();
  const values = track.values;
  const frames = Math.floor(values.length / size);
  if (frames < 2 || size === 0) return false;
  const isQuaternion = size === 4 && track.name.endsWith(".quaternion");
  for (let frame = 1; frame < frames; frame++) {
    const offset = frame * size;
    let diff = 0;
    let flipped = 0;
    for (let component = 0; component < size; component++) {
      diff = Math.max(diff, Math.abs(values[offset + component] - values[component]));
      if (isQuaternion) {
        flipped = Math.max(flipped, Math.abs(values[offset + component] + values[component]));
      }
    }
    // Quaternions q and -q are the same rotation: ignore sign flips of constant tracks.
    if ((isQuaternion ? Math.min(diff, flipped) : diff) > MOVING_EPSILON) return true;
  }
  return false;
}

/** Bone names driven by at least one clip in `clips` (tracks that actually change over time). */
export function animatedBoneNames(
  root: THREE.Object3D,
  clips: readonly THREE.AnimationClip[] | null | undefined
): Set<string> {
  const names = new Set<string>();
  if (!clips?.length) return names;
  const bones = new Set<string>();
  root.traverse((object) => {
    if ((object as THREE.Bone).isBone || object.type === "Bone") bones.add(object.name);
  });
  for (const clip of clips) {
    for (const track of clip.tracks) {
      const node = trackNodeName(track);
      if (!node || !bones.has(node) || names.has(node)) continue;
      if (trackMoves(track)) names.add(node);
    }
  }
  return names;
}

/**
 * SkeletonHelper restricted to `allowedNames` (animated bones). When there is no
 * animation, no varying track or no drawable segment, the full skeleton is kept.
 */
export function createSkeletonHelper(
  target: THREE.Object3D,
  allowedNames?: ReadonlySet<string> | null
): THREE.SkeletonHelper {
  const helper = new THREE.SkeletonHelper(target);
  if (!allowedNames || allowedNames.size === 0) return helper;
  const filtered = helper.bones.filter((bone) => allowedNames.has(bone.name));
  const drawable = filtered.filter((bone) => bone.parent && (bone.parent as THREE.Bone).isBone);
  if (filtered.length === 0 || drawable.length === 0) return helper;

  helper.bones = filtered;
  helper.geometry.dispose();
  const positions = new Float32Array(drawable.length * 2 * 3);
  const colors = new Float32Array(drawable.length * 2 * 3);
  for (let index = 0; index < drawable.length; index++) {
    colors.set([0, 0, 1, 0, 1, 0], index * 6);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  helper.geometry = geometry;
  return helper;
}
