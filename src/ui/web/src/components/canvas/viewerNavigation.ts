import * as THREE from "three";
import type { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export type ViewAxis = "+x" | "-x" | "+y" | "-y" | "+z" | "-z";

export function axisVector(axis: ViewAxis): THREE.Vector3 {
  switch (axis) {
    case "+x":
      return new THREE.Vector3(1, 0, 0);
    case "-x":
      return new THREE.Vector3(-1, 0, 0);
    case "+y":
      return new THREE.Vector3(0.0001, 1, 0.0001).normalize();
    case "-y":
      return new THREE.Vector3(0.0001, -1, 0.0001).normalize();
    case "+z":
      return new THREE.Vector3(0, 0, 1);
    case "-z":
      return new THREE.Vector3(0, 0, -1);
  }
}

export function orbitCameraBy(
  controls: OrbitControls | null,
  dx: number,
  dy: number,
  sensitivity = 0.006
) {
  if (!controls) return;
  const camera = controls.object;
  const offset = camera.position.clone().sub(controls.target);
  const spherical = new THREE.Spherical().setFromVector3(offset);
  spherical.theta -= dx * sensitivity;
  spherical.phi = THREE.MathUtils.clamp(
    spherical.phi - dy * sensitivity,
    0.02,
    Math.PI - 0.02
  );
  camera.position.copy(controls.target).add(offset.setFromSpherical(spherical));
  camera.lookAt(controls.target);
  controls.update();
}

export function zoomCameraBy(
  camera: THREE.Camera | null,
  controls: OrbitControls | null,
  delta: number
) {
  if (!camera || !controls) return;
  const offset = camera.position.clone().sub(controls.target);
  const distance = offset.length();
  if (!Number.isFinite(distance) || distance <= 0) return;
  const nextDistance = THREE.MathUtils.clamp(distance * Math.exp(delta * 0.0012), 0.05, 500);
  offset.setLength(nextDistance);
  camera.position.copy(controls.target).add(offset);
  camera.lookAt(controls.target);
  controls.update();
}

export function animateCameraSnap(
  camera: THREE.Camera | null,
  controls: OrbitControls | null,
  axis: ViewAxis,
  duration = 260
) {
  if (!camera || !controls) return () => undefined;
  const target = controls.target.clone();
  const startOffset = camera.position.clone().sub(target);
  const radius = startOffset.length() || 2;
  const start = new THREE.Spherical().setFromVector3(startOffset);
  const endVector = axisVector(axis).multiplyScalar(radius);
  const end = new THREE.Spherical().setFromVector3(endVector);

  let deltaTheta = end.theta - start.theta;
  while (deltaTheta > Math.PI) deltaTheta -= Math.PI * 2;
  while (deltaTheta < -Math.PI) deltaTheta += Math.PI * 2;

  const started = performance.now();
  let raf = 0;
  const tick = (now: number) => {
    const progress = Math.min(1, (now - started) / duration);
    const eased = 1 - Math.pow(1 - progress, 3);
    const spherical = new THREE.Spherical(
      radius,
      THREE.MathUtils.lerp(start.phi, end.phi, eased),
      start.theta + deltaTheta * eased
    );
    camera.position.copy(target).add(startOffset.setFromSpherical(spherical));
    camera.lookAt(target);
    controls.update();
    if (progress < 1) raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(raf);
}
