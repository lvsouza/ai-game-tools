import {
  Bone,
  type BufferGeometry,
  type Mesh,
  type Object3D,
  Quaternion,
  type Raycaster,
  Vector3,
  type PerspectiveCamera,
  type Intersection,
} from "three";

/** Helpers adapted from Mesh2Motion's Utilities (MIT). */
export function worldPositionFromObject(object: Object3D): Vector3 {
  const position = new Vector3();
  object.getWorldPosition(position);
  return position;
}

export function directionBetweenPoints(a: Vector3, b: Vector3): Vector3 {
  return b.clone().sub(a).normalize();
}

export function isLeafBone(bone: Bone): boolean {
  if (bone.children.length > 0) return false;
  const name = bone.name.toLowerCase();
  return name.includes("leaf") || name.includes("tip");
}

export function primaryChildBone(bone: Bone): Bone | undefined {
  const children = bone.children.filter((child): child is Bone => child instanceof Bone);
  return children.find((child) => isLeafBone(child)) ?? children[0];
}

export function boneMidpointToChild(bone: Bone): Vector3 {
  const bonePosition = worldPositionFromObject(bone);
  const child = primaryChildBone(bone);
  if (!child) return bonePosition;
  return new Vector3().lerpVectors(bonePosition, worldPositionFromObject(child), 0.5);
}

export function boneListFromHierarchy(root: Object3D): Bone[] {
  const bones: Bone[] = [];
  root.traverse((object) => {
    if (object instanceof Bone) bones.push(object);
  });
  return bones;
}

export function calculateBoneBaseName(boneName: string): string {
  let normalized = boneName.toLowerCase().replace(/(_r|_l|_right|_left)$/, "");
  normalized = normalized.replace(/^(r_|l_|right_|left_)/, "");
  return normalized;
}

export function normalizedMousePosition(
  event: MouseEvent | PointerEvent,
  rect?: DOMRect
): { x: number; y: number } {
  if (rect) {
    return {
      x: ((event.clientX - rect.left) / rect.width) * 2 - 1,
      y: -((event.clientY - rect.top) / rect.height) * 2 + 1,
    };
  }
  return {
    x: (event.clientX / window.innerWidth) * 2 - 1,
    y: -(event.clientY / window.innerHeight) * 2 + 1,
  };
}

export function boneFromScreenPick(
  camera: PerspectiveCamera,
  event: MouseEvent | PointerEvent,
  bones: Bone[],
  rect?: DOMRect
): { bone: Bone | null; distance: number } {
  const mouse = normalizedMousePosition(event, rect);
  let closest: Bone | null = null;
  let closestDistance = Infinity;
  for (const bone of bones) {
    const point = worldPositionFromObject(bone).project(camera);
    const distance = Math.hypot(mouse.x - point.x, mouse.y - point.y);
    if (distance < closestDistance) {
      closest = bone;
      closestDistance = distance;
    }
  }
  return { bone: closest, distance: closestDistance };
}

export function positionTrackingBoneFor(skeletonType: string): string {
  const map: Record<string, string> = {
    human: "pelvis",
    fox: "hips",
    bird: "hips",
    dragon: "hips",
    kaiju: "hips",
    spider: "hips",
    snake: "head",
    shark: "pelvis",
    fish: "pelvis",
    horse: "hips",
  };
  return map[skeletonType] ?? "hips";
}

export function intersectionPointOnSegment(
  first: Vector3,
  last: Vector3
): Vector3 {
  return first.clone().add(last).multiplyScalar(0.5);
}

export function boneRaycast(
  camera: PerspectiveCamera,
  event: MouseEvent | PointerEvent,
  raycaster: Raycaster,
  rect?: DOMRect
): { bone: Bone | null; distance: number } {
  void raycaster;
  void camera;
  void event;
  void rect;
  return { bone: null, distance: Infinity };
}

export type { BufferGeometry, Mesh, Intersection, Quaternion };
