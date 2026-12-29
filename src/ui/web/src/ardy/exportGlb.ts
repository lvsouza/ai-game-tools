import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { FBXLoader } from "three/examples/jsm/loaders/FBXLoader.js";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { AnimationUtils } from "three";
import type { ArdyClip } from "./types";

function uniqueAnimationName(raw: string, used: Set<string>): string {
  const base = String(raw ?? "").trim() || "Animation";
  let candidate = base;
  let suffix = 2;
  while (used.has(candidate.toLowerCase())) {
    candidate = `${base} (${suffix})`;
    suffix += 1;
  }
  used.add(candidate.toLowerCase());
  return candidate;
}

function pickAnimation(
  animations: THREE.AnimationClip[],
  animation: { clip: ArdyClip | null }
): THREE.AnimationClip | null {
  const clip = animation.clip;
  if (!clip || animations.length === 0) return null;
  const wanted = (clip.gltfAnimation || clip.actionName || "").toLowerCase();
  let found = wanted
    ? animations.find((item) => item.name.toLowerCase() === wanted)
    : undefined;
  if (!found && wanted) {
    found = animations.find(
      (item) =>
        item.name.toLowerCase().includes(wanted) ||
        wanted.includes(item.name.toLowerCase())
    );
  }
  if (
    !found &&
    clip.sourceIndex !== undefined &&
    clip.sourceIndex >= 0 &&
    clip.sourceIndex < animations.length
  ) {
    found = animations[clip.sourceIndex];
  }
  return found || null;
}

function validateClipTracks(clip: THREE.AnimationClip, root: THREE.Object3D): void {
  for (const track of clip.tracks) {
    const parsed = THREE.PropertyBinding.parseTrackName(track.name);
    if (!parsed.nodeName) {
      throw new Error(`Animation track without a node: ${track.name}`);
    }
    const node =
      THREE.PropertyBinding.findNode(root, parsed.nodeName) ||
      root.getObjectByName(parsed.nodeName);
    if (!node) {
      throw new Error(`Rig node not found for animation track: ${parsed.nodeName}`);
    }
  }
}

export async function exportArdyGlb(options: {
  targetUrl: string;
  targetName: string;
  animations: Array<{ name: string; clip: ArdyClip | null }>;
  alignGround?: boolean;
  onProgress?: (message: string) => void;
}): Promise<Blob> {
  const { targetUrl, targetName, animations, alignGround = false, onProgress } = options;
  if (!targetUrl) throw new Error("Missing target model URL");
  const ready = animations.filter(
    (animation): animation is { name: string; clip: ArdyClip } =>
      Boolean(animation.clip)
  );
  if (ready.length === 0) throw new Error("No generated animations to export");

  const gltfLoader = new GLTFLoader();
  gltfLoader.setMeshoptDecoder(MeshoptDecoder);
  const fbxLoader = new FBXLoader();
  onProgress?.("Loading target model…");
  let baseScene: THREE.Group;
  if (/\.fbx($|\?)/i.test(targetName)) {
    const object = await fbxLoader.loadAsync(targetUrl);
    baseScene = object;
  } else {
    const gltf = await gltfLoader.loadAsync(targetUrl);
    baseScene = gltf.scene;
  }

  if (alignGround) {
    baseScene.updateMatrixWorld(true);
    const bounds = new THREE.Box3().setFromObject(baseScene);
    if (!bounds.isEmpty()) {
      baseScene.position.y -= bounds.min.y;
      baseScene.updateMatrixWorld(true);
      const grounded = new THREE.Group();
      grounded.name = "ARDY_GroundedModel";
      grounded.add(baseScene);
      baseScene = grounded;
    }
  }

  const cache = new Map<string, THREE.AnimationClip[]>();
  const loaded: {
    animation: { name: string; clip: ArdyClip };
    source: THREE.AnimationClip;
  }[] = [];
  for (let index = 0; index < ready.length; index += 1) {
    const animation = ready[index];
    const clipMeta = animation.clip!;
    onProgress?.(`Loading animation ${index + 1}/${ready.length}…`);
    let sourceClips = cache.get(clipMeta.artifactUrl);
    if (!sourceClips) {
      const loadedGltf = await gltfLoader.loadAsync(clipMeta.artifactUrl);
      sourceClips = loadedGltf.animations;
      cache.set(clipMeta.artifactUrl, sourceClips);
    }
    const picked = pickAnimation(sourceClips, animation);
    if (!picked) {
      throw new Error(`Animation clip not found for ${animation.name}`);
    }
    loaded.push({ animation, source: picked });
  }

  const usedNames = new Set<string>();
  const clips: THREE.AnimationClip[] = [];
  for (const { animation, source } of loaded) {
    const clipMeta = animation.clip!;
    const fps = clipMeta.fps || 30;
    const totalFrames = Math.max(
      1,
      Math.round(clipMeta.sourceDurationFrames || source.duration * fps)
    );
    const startFrame = Math.max(0, Math.min(totalFrames - 1, clipMeta.trimInFrame));
    const endFrame = Math.max(startFrame + 1, Math.min(totalFrames, clipMeta.trimOutFrame));
    let clip: THREE.AnimationClip;
    if (startFrame === 0 && endFrame >= totalFrames) {
      clip = source.clone();
    } else {
      clip = AnimationUtils.subclip(source, source.name, startFrame, endFrame, fps);
    }
    clip.name = uniqueAnimationName(animation.name, usedNames);
    validateClipTracks(clip, baseScene);
    clips.push(clip);
  }

  onProgress?.("Exporting GLB…");
  const exporter = new GLTFExporter();
  const exported = await exporter.parseAsync(baseScene, {
    binary: true,
    animations: clips,
    onlyVisible: false,
    trs: false,
  });
  if (exported instanceof ArrayBuffer) {
    return new Blob([exported], { type: "model/gltf-binary" });
  }
  if (Array.isArray(exported) && exported[0] instanceof ArrayBuffer) {
    return new Blob([exported[0]], { type: "model/gltf-binary" });
  }
  return new Blob([JSON.stringify(exported)], { type: "model/gltf+json" });
}
