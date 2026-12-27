import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import type { ViewerLighting, ViewerShading } from "../../types";

const LIGHTING_PRESETS: Record<
  ViewerLighting,
  { ambient: number; key: number; rim: number; environment: number }
> = {
  studio: { ambient: 0.35, key: 1.7, rim: 0.35, environment: 0.55 },
  neutral: { ambient: 0.75, key: 1.15, rim: 0.12, environment: 0.8 },
  contrast: { ambient: 0.12, key: 2.4, rim: 0.35, environment: 0.35 },
};

const STAGE_LIGHT_COLOR = 0xffffff;

export function createViewerRenderer() {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1;
  return renderer;
}

export function ensureStageLights(scene: THREE.Scene) {
  const existing = new Map<string, THREE.Object3D>();
  scene.traverse((object) => {
    const id = object.userData?.stageLight as string | undefined;
    if (id && !existing.has(id)) existing.set(id, object);
  });
  const preset = LIGHTING_PRESETS.studio;

  const existingAmbient = existing.get("ambient");
  const ambient =
    existingAmbient instanceof THREE.AmbientLight
      ? existingAmbient
      : new THREE.AmbientLight(STAGE_LIGHT_COLOR, preset.ambient);
  if (ambient !== existingAmbient) {
    existingAmbient?.removeFromParent();
    ambient.name = "stage-ambient";
    ambient.userData.stageLight = "ambient";
    scene.add(ambient);
  }
  ambient.color.setHex(STAGE_LIGHT_COLOR);

  const existingKey = existing.get("key");
  const key =
    existingKey instanceof THREE.DirectionalLight
      ? existingKey
      : new THREE.DirectionalLight(STAGE_LIGHT_COLOR, preset.key);
  if (key !== existingKey) {
    existingKey?.removeFromParent();
    key.name = "stage-key";
    key.userData.stageLight = "key";
    scene.add(key);
  }
  key.color.setHex(STAGE_LIGHT_COLOR);
  key.position.set(3, 5, 2);

  const existingRim = existing.get("rim");
  const rim =
    existingRim instanceof THREE.DirectionalLight
      ? existingRim
      : new THREE.DirectionalLight(STAGE_LIGHT_COLOR, preset.rim);
  if (rim !== existingRim) {
    existingRim?.removeFromParent();
    rim.name = "stage-rim";
    rim.userData.stageLight = "rim";
    scene.add(rim);
  }
  rim.color.setHex(STAGE_LIGHT_COLOR);
  rim.position.set(-4, 2, -3);
}

export function attachStageEnvironment(scene: THREE.Scene, renderer: THREE.WebGLRenderer) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const target = pmrem.fromScene(new RoomEnvironment(), 0.04);
  scene.environment = target.texture;
  return () => {
    if (scene.environment === target.texture) scene.environment = null;
    target.dispose();
    pmrem.dispose();
  };
}

export function applySceneLighting(scene: THREE.Scene, lighting: ViewerLighting) {
  ensureStageLights(scene);
  const preset = LIGHTING_PRESETS[lighting] || LIGHTING_PRESETS.studio;
  scene.environmentIntensity = preset.environment;
  scene.traverse((object) => {
    if (object.userData?.stageLight === "ambient" && object instanceof THREE.AmbientLight) {
      object.intensity = preset.ambient;
    } else if (object.userData?.stageLight === "key" && object instanceof THREE.DirectionalLight) {
      object.intensity = preset.key;
    } else if (object.userData?.stageLight === "rim" && object instanceof THREE.DirectionalLight) {
      object.intensity = preset.rim;
    }
  });
}

export function applySceneGrid(scene: THREE.Scene, visible: boolean) {
  scene.traverse((object) => {
    if (object.userData?.stageGrid) object.visible = visible;
  });
}

function clayMaterial(source: THREE.Material): THREE.Material {
  const previous = source.userData?.stageClayMaterial as THREE.Material | undefined;
  if (previous) return previous;
  const clay = new THREE.MeshStandardMaterial({
    color: 0xc4c9d6,
    roughness: 0.72,
    metalness: 0.02,
    side: THREE.DoubleSide,
  });
  clay.name = "stage-clay-material";
  source.userData = { ...(source.userData || {}), stageClayMaterial: clay };
  return clay;
}

export function applyShadingMode(root: THREE.Object3D | null, shading: ViewerShading) {
  root?.traverse((object) => {
    const mesh = object as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    if (!mesh.userData.stageOriginalMaterial) {
      mesh.userData.stageOriginalMaterial = mesh.material;
    }
    const original = mesh.userData.stageOriginalMaterial as THREE.Material | THREE.Material[];
    if (shading === "clay") {
      mesh.material = Array.isArray(original)
        ? original.map((material) => clayMaterial(material))
        : clayMaterial(original);
      return;
    }
    mesh.material = original;
    const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    materials.forEach((material) => {
      const flag = material as THREE.Material & { wireframe?: boolean };
      if (flag.wireframe !== undefined) {
        flag.wireframe = shading === "wireframe";
        flag.needsUpdate = true;
      }
    });
  });
}

export function updateCameraClipping(
  camera: THREE.PerspectiveCamera | THREE.OrthographicCamera,
  target: THREE.Vector3
) {
  const distance = camera.position.distanceTo(target);
  if (!Number.isFinite(distance) || distance <= 0) return;
  const near = Math.max(0.0001, distance / 1000);
  const far = Math.max(2000, distance * 100);
  if (near === camera.near && far === camera.far) return;
  camera.near = near;
  camera.far = far;
  camera.updateProjectionMatrix();
}

export function frameObject(
  camera: THREE.PerspectiveCamera | THREE.OrthographicCamera,
  controls: { target: THREE.Vector3; update: () => void },
  box: THREE.Box3,
  direction = new THREE.Vector3(0.7, 0.55, 0.7),
  padding = 1.6
) {
  if (box.isEmpty()) return;
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const maxDim = Math.max(size.x, size.y, size.z) || 1;
  const fov = camera instanceof THREE.PerspectiveCamera ? camera.fov : 45;
  const distance = (maxDim / (2 * Math.tan((fov * Math.PI) / 360))) * padding || 2;
  camera.position.copy(center).add(direction.clone().normalize().multiplyScalar(distance));
  updateCameraClipping(camera, center);
  controls.target.copy(center);
  controls.update();
}
