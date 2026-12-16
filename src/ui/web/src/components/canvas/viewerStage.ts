import * as THREE from "three";
import type { ViewerLighting, ViewerShading } from "../../types";

const LIGHTING_PRESETS: Record<
  ViewerLighting,
  { ambient: number; key: number; rim: number; environment: number }
> = {
  studio: { ambient: 0.55, key: 2.1, rim: 0.8, environment: 0.6 },
  neutral: { ambient: 1.15, key: 1.25, rim: 0.25, environment: 0.75 },
  contrast: { ambient: 0.22, key: 2.9, rim: 1.15, environment: 0.4 },
};

export function applySceneLighting(scene: THREE.Scene, lighting: ViewerLighting) {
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
    side: source.side ?? THREE.FrontSide,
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
  camera.near = Math.max(0.001, distance / 1000);
  camera.far = Math.max(2000, distance * 100);
  camera.updateProjectionMatrix();
  controls.target.copy(center);
  controls.update();
}
