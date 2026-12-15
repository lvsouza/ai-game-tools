import { Vector3 } from "three";

/** Deterministic palette used for weight preview / painted vertex colors. */
export function generateDeterministicBoneColors(count: number): Vector3[] {
  let r = 0.2;
  let g = 0.5;
  let b = 0.8;
  const darken = 0.8;
  const colors: Vector3[] = [];
  const step = [-0.1, 0.1, 0.3];
  for (let i = 0; i < count; i++) {
    r = (r + step[0] + 1) % 1;
    g = (g + step[1] + 1) % 1;
    b = (b + step[2] + 1) % 1;
    colors.push(new Vector3(r * darken, g * darken, b * darken));
  }
  return colors;
}
