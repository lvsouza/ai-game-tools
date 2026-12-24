import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { FBXLoader } from "three/examples/jsm/loaders/FBXLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { TransformControls } from "three/examples/jsm/controls/TransformControls.js";
import { Bone, Grid3x3, Magnet, Move, RotateCw, Scan, Sun } from "lucide-react";
import { useWorkspace } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import { activeAnimation, activePromptAt, animationIsBusy } from "../../ardy/timeline";
import {
  trackMeta,
  type ArdyAnimation,
  type ArdyClip,
  type ArdyConstraint,
  type ArdyTrack,
} from "../../ardy/types";
import { disposeObjectTree } from "../../utils/dispose";
import { OrientationGizmo } from "../OrientationGizmo";
import {
  RailButton,
  RailGlyph,
  ViewerControlRail,
} from "../ViewerControlRail";
import {
  applySceneGrid,
  applySceneLighting,
  applyShadingMode,
  frameObject,
} from "../canvas/viewerStage";
import {
  animateCameraSnap,
  orbitCameraBy,
  zoomCameraBy,
  type ViewAxis,
} from "../canvas/viewerNavigation";

interface ArdyViewportProps {
  targetUrl: string | null;
  targetName: string;
  waypointMode: boolean;
}

interface BindTransform {
  position: THREE.Vector3;
  quaternion: THREE.Quaternion;
  scale: THREE.Vector3;
}

function pickAnimation(
  animations: THREE.AnimationClip[],
  clip: ArdyClip
): THREE.AnimationClip | null {
  if (animations.length === 0) return null;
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

const UP = new THREE.Vector3(0, 1, 0);

function normalizeBoneName(name: string): string {
  return String(name || "").toLowerCase().replace(/[^a-z0-9]/g, "");
}

const SOURCE_BONES: Record<string, string[]> = {
  fullbody: ["Hips", "Pelvis", "Root"],
  "left-hand": ["LeftHand"],
  "right-hand": ["RightHand"],
  "left-foot": ["LeftFoot"],
  "right-foot": ["RightFoot"],
};

const FALLBACK_ALIASES: Record<string, string[]> = {
  fullbody: ["hips", "pelvis"],
  "left-hand": ["lefthand", "handl", "lhand"],
  "right-hand": ["righthand", "handr", "rhand"],
  "left-foot": ["leftfoot", "footl", "lfoot"],
  "right-foot": ["rightfoot", "footr", "rfoot"],
};

function findBoneForConstraint(
  root: THREE.Object3D,
  clip: ArdyClip,
  track: ArdyTrack
): THREE.Object3D | null {
  if (track === "root2d") return null;
  const objects: THREE.Object3D[] = [];
  root.traverse((object) => {
    if (object.name) objects.push(object);
  });
  const byName = (wanted: string) => {
    const norm = normalizeBoneName(wanted);
    if (!norm) return null;
    return (
      objects.find((object) => normalizeBoneName(object.name) === norm) ||
      objects.find((object) => normalizeBoneName(object.name).includes(norm)) ||
      null
    );
  };
  const boneMap = clip.boneMap || {};
  const mapKeys = Object.keys(boneMap);
  for (const candidate of SOURCE_BONES[track] || []) {
    const key = mapKeys.find(
      (item) => normalizeBoneName(item) === normalizeBoneName(candidate)
    );
    if (key) {
      const hit = byName(boneMap[key]);
      if (hit) return hit;
    }
  }
  for (const alias of FALLBACK_ALIASES[track] || []) {
    const hit = objects.find((object) => {
      const name = normalizeBoneName(object.name);
      return name === alias || name.includes(alias);
    });
    if (hit) return hit;
  }
  if (track === "fullbody") {
    const bone = objects.find(
      (object) =>
        (object as THREE.Bone).isBone &&
        (!object.parent || !(object.parent as THREE.Bone).isBone)
    );
    if (bone) return bone;
  }
  return null;
}

export function ArdyViewport({ targetUrl, targetName, waypointMode }: ArdyViewportProps) {
  const snapshot = useArdyStore();
  const { viewerPrefs, setViewerPref, t } = useWorkspace();
  const animation = activeAnimation(snapshot);
  const clip = animation?.clip || null;
  const constraints = animation?.constraints || [];
  const mountRef = useRef<HTMLDivElement | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const overlayRef = useRef<THREE.Group | null>(null);
  const alignmentGroupRef = useRef<THREE.Group | null>(null);
  const baseRootRef = useRef<THREE.Object3D | null>(null);
  const gizmoRef = useRef<TransformControls | null>(null);
  const gizmoHelperRef = useRef<THREE.Object3D | null>(null);
  const pivotRef = useRef<THREE.Object3D | null>(null);
  const draggingRef = useRef(false);
  const baseQuatRef = useRef(new THREE.Quaternion());
  const activeEditRef = useRef<{
    id: string;
    animationId: string;
    handle: "start" | "end";
    track: ArdyTrack;
    kind: "keyframe" | "interval";
  } | null>(null);
  const applyPivotRef = useRef<() => void>(() => undefined);
  const skeletonHelperRef = useRef<THREE.SkeletonHelper | null>(null);
  const mixerRef = useRef<THREE.AnimationMixer | null>(null);
  const actionsRef = useRef<Map<string, THREE.AnimationAction>>(new Map());
  const activeClipIdRef = useRef<string | null>(null);
  const bindPoseRef = useRef<Map<THREE.Object3D, BindTransform>>(new Map());
  const modelHeightRef = useRef(1.7);
  const prefsRef = useRef(viewerPrefs);
  prefsRef.current = viewerPrefs;
  const pointerStartRef = useRef<{ x: number; y: number } | null>(null);
  const hasSkeletonRef = useRef(false);
  const [status, setStatus] = useState<"loading" | "ready" | "error" | "empty">("empty");
  const [errorText, setErrorText] = useState("");
  const [hasSkeleton, setHasSkeleton] = useState(false);
  const [transformMode, setTransformMode] = useState<"translate" | "rotate">("translate");
  const [snapEnabled, setSnapEnabled] = useState(true);
  const [dragging, setDragging] = useState(false);
  const activeBusy = animationIsBusy(animation);

  const clipKey = clip
    ? `${animation?.id}:${clip.artifactUrl}:${clip.sourceIndex ?? 0}:${clip.gltfAnimation || clip.actionName}`
    : `${animation?.id || "none"}:no-clip`;
  const baseKey = clip ? clip.artifactUrl : targetUrl || "";

  // -------------------------------------------------------------- scene setup
  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;
    const width = mount.clientWidth || 600;
    const height = mount.clientHeight || 400;
    const scene = new THREE.Scene();
    sceneRef.current = scene;
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.01, 2000);
    camera.position.set(2.2, 1.7, 2.4);
    cameraRef.current = camera;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (error) {
      setStatus("error");
      setErrorText(
        t("WebGL is unavailable in this browser{detail}.", {
          detail: error instanceof Error ? ` (${error.message})` : "",
        })
      );
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    rendererRef.current = renderer;
    mount.appendChild(renderer.domElement);

    const pmrem = new THREE.PMREMGenerator(renderer);
    const environment = pmrem.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = environment.texture;
    scene.background = new THREE.Color(0x0b0e15);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = prefsRef.current.auto_rotate;
    controls.autoRotateSpeed = 1.3;
    controls.target.set(0, 1, 0);
    controlsRef.current = controls;

    const ambient = new THREE.AmbientLight(0xffffff, 0.55);
    ambient.userData.stageLight = "ambient";
    scene.add(ambient);
    const key = new THREE.DirectionalLight(0xffffff, 2.1);
    key.position.set(3, 5, 2);
    key.userData.stageLight = "key";
    scene.add(key);
    const rim = new THREE.DirectionalLight(0x7c6cff, 0.8);
    rim.position.set(-4, 2, -3);
    rim.userData.stageLight = "rim";
    scene.add(rim);

    const grid = new THREE.GridHelper(20, 40, 0x2a3142, 0x171d2a);
    grid.position.y = -0.002;
    grid.userData.stageGrid = true;
    scene.add(grid);
    const overlay = new THREE.Group();
    overlay.name = "ardy-constraints";
    scene.add(overlay);
    overlayRef.current = overlay;

    const alignment = new THREE.Group();
    alignment.name = "ardy-ground-alignment";
    scene.add(alignment);
    alignmentGroupRef.current = alignment;

    const pivot = new THREE.Object3D();
    pivot.name = "ardy-edit-pivot";
    pivot.visible = false;
    scene.add(pivot);
    pivotRef.current = pivot;

    const gizmo = new TransformControls(camera, renderer.domElement);
    gizmo.setSize(0.85);
    gizmo.setSpace("world");
    const gizmoHelper = gizmo.getHelper();
    gizmoHelper.visible = false;
    scene.add(gizmoHelper);
    gizmoRef.current = gizmo;
    gizmoHelperRef.current = gizmoHelper;
    gizmo.addEventListener("dragging-changed", (event) => {
      const active = Boolean((event as { value?: boolean }).value);
      draggingRef.current = active;
      controls.enabled = !active;
      setDragging(active);
    });
    gizmo.addEventListener("objectChange", () => {
      if (draggingRef.current) applyPivotRef.current();
    });

    applySceneLighting(scene, prefsRef.current.lighting);
    applySceneGrid(scene, prefsRef.current.grid);

    const resize = () => {
      const w = mount.clientWidth;
      const h = mount.clientHeight;
      if (!w || !h) return;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(mount);

    const restoreBindPose = () => {
      const pose = bindPoseRef.current;
      for (const [object, transform] of pose) {
        object.position.copy(transform.position);
        object.quaternion.copy(transform.quaternion);
        object.scale.copy(transform.scale);
      }
      baseRootRef.current?.updateMatrixWorld(true);
    };

    let raf = 0;
    const loop = () => {
      raf = requestAnimationFrame(loop);
      controls.update();
      const state = ardyStore.getSnapshot();
      const active = activeAnimation(state);
      const activeClip = active?.clip || null;
      const mixer = mixerRef.current;
      const actions = actionsRef.current;
      if (mixer && actions.size > 0) {
        if (!active || !activeClip) {
          if (activeClipIdRef.current !== null) {
            for (const action of actions.values()) action.stop();
            activeClipIdRef.current = null;
            restoreBindPose();
          }
        } else {
          const action = actions.get(active.id);
          if (action) {
            if (activeClipIdRef.current !== active.id) {
              for (const item of actions.values()) item.stop();
              action.reset();
              action.play();
              action.paused = true;
              activeClipIdRef.current = active.id;
            }
            const frame = Math.min(
              activeClip.trimOutFrame,
              activeClip.trimInFrame + active.playheadFrame
            );
            action.time = Math.max(0, frame / (activeClip.fps || state.fps));
            mixer.update(0);
          }
        }
      } else if (activeClipIdRef.current !== null) {
        activeClipIdRef.current = null;
        restoreBindPose();
      }
      renderer.render(scene, camera);
    };
    loop();

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      gizmo.detach();
      gizmo.dispose();
      if (gizmoHelper.parent === scene) scene.remove(gizmoHelper);
      if (pivot.parent === scene) scene.remove(pivot);
      if (alignment.parent === scene) scene.remove(alignment);
      controls.dispose();
      scene.environment = null;
      environment.dispose();
      pmrem.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) {
        mount.removeChild(renderer.domElement);
      }
      rendererRef.current = null;
      controlsRef.current = null;
      sceneRef.current = null;
      cameraRef.current = null;
      overlayRef.current = null;
      alignmentGroupRef.current = null;
      gizmoRef.current = null;
      gizmoHelperRef.current = null;
      pivotRef.current = null;
    };
  }, [t]);

  // --------------------------------------------------------------- load model
  useEffect(() => {
    if (!baseKey) {
      setStatus("empty");
      return;
    }
    let disposed = false;
    const scene = sceneRef.current;
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!scene || !camera || !controls) return;
    setStatus("loading");
    setErrorText("");
    const loader = new GLTFLoader();
    const fbxLoader = new FBXLoader();
    const currentAnimation = activeAnimation(ardyStore.getSnapshot());
    const loadScene = async (
      url: string
    ): Promise<{ scene: THREE.Group; animations: THREE.AnimationClip[] }> => {
      if (url === targetUrl && /\.fbx($|\?)/i.test(targetName)) {
        const object = await fbxLoader.loadAsync(url);
        return { scene: object, animations: object.animations || [] };
      }
      const gltf = await loader.loadAsync(url);
      return { scene: gltf.scene, animations: gltf.animations };
    };

    (async () => {
      try {
        let baseUrl = baseKey;
        let baseGltf: { scene: THREE.Group; animations: THREE.AnimationClip[] };
        try {
          baseGltf = await loadScene(baseUrl);
        } catch (error) {
          if (targetUrl && targetUrl !== baseUrl) {
            baseUrl = targetUrl;
            baseGltf = await loadScene(baseUrl);
          } else {
            throw error;
          }
        }
        if (disposed) return;

        const animationsByUrl = new Map<string, THREE.AnimationClip[]>();
        animationsByUrl.set(baseUrl, baseGltf.animations);

        if (mixerRef.current) {
          mixerRef.current.stopAllAction();
          mixerRef.current.uncacheRoot(baseRootRef.current || baseGltf.scene);
        }
        actionsRef.current.clear();
        activeClipIdRef.current = null;
        if (baseRootRef.current) {
          const previousRoot = baseRootRef.current;
          if (previousRoot.parent) previousRoot.parent.remove(previousRoot);
          disposeObjectTree(previousRoot);
          baseRootRef.current = null;
        }
        if (skeletonHelperRef.current) {
          scene.remove(skeletonHelperRef.current);
          disposeObjectTree(skeletonHelperRef.current);
          skeletonHelperRef.current = null;
        }

        const root = baseGltf.scene;
        baseRootRef.current = root;
        root.traverse((object) => {
          const mesh = object as THREE.Mesh;
          if (!mesh.isMesh) return;
          applyShadingMode(mesh, prefsRef.current.shading);
        });
        const alignment = alignmentGroupRef.current;
        alignment?.position.set(0, 0, 0);
        alignment?.updateMatrixWorld(true);
        if (alignment) alignment.add(root);
        else scene.add(root);
        root.updateMatrixWorld(true);
        applyShadingMode(root, prefsRef.current.shading);

        bindPoseRef.current = new Map();
        root.traverse((object) => {
          bindPoseRef.current.set(object, {
            position: object.position.clone(),
            quaternion: object.quaternion.clone(),
            scale: object.scale.clone(),
          });
        });
        const box = new THREE.Box3().setFromObject(root);
        const restMinY = box.isEmpty() ? 0 : box.min.y;
        const groundOffsetY = Number.isFinite(restMinY) ? -restMinY : 0;
        ardyStore.setGroundOffsetY(groundOffsetY);
        if (alignment) {
          alignment.position.y = ardyStore.getSnapshot().groundAlignment.enabled
            ? groundOffsetY
            : 0;
          alignment.updateMatrixWorld(true);
        }
        const framedBox = new THREE.Box3().setFromObject(root);
        const height = framedBox.getSize(new THREE.Vector3()).y || 1.7;
        modelHeightRef.current = Math.max(0.5, height);
        frameObject(camera, controls, framedBox, new THREE.Vector3(0.7, 0.55, 0.7), 1.55);

        const helper = new THREE.SkeletonHelper(root);
        if (helper.bones.length > 0) {
          helper.visible = prefsRef.current.skeleton;
          helper.renderOrder = 999;
          scene.add(helper);
          skeletonHelperRef.current = helper;
          hasSkeletonRef.current = true;
          setHasSkeleton(true);
        } else {
          disposeObjectTree(helper);
          hasSkeletonRef.current = false;
          setHasSkeleton(false);
        }

        const mixer = new THREE.AnimationMixer(root);
        const actions = new Map<string, THREE.AnimationAction>();
        if (currentAnimation && currentAnimation.clip) {
          const sourceClip = currentAnimation.clip;
          const animations = baseGltf.animations;
          const picked = pickAnimation(animations, sourceClip);
          if (picked) {
            const action = mixer.clipAction(picked);
            action.clampWhenFinished = true;
            actions.set(currentAnimation.id, action);
          }
        }
        mixerRef.current = mixer;
        actionsRef.current = actions;
        setStatus("ready");
      } catch (error) {
        if (disposed) return;
        setStatus("error");
        setErrorText(
          t("Could not load the model in the ARDY preview: {error}", {
            error: error instanceof Error ? error.message : String(error),
          })
        );
      }
    })();

    return () => {
      disposed = true;
    };
  }, [baseKey, clipKey, targetUrl, targetName, animation?.id, t]);

  // -------------------------------------------------------------- preferences
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return;
    applySceneLighting(scene, viewerPrefs.lighting);
    applySceneGrid(scene, viewerPrefs.grid);
    applyShadingMode(baseRootRef.current, viewerPrefs.shading);
    if (controlsRef.current) controlsRef.current.autoRotate = viewerPrefs.auto_rotate;
    if (skeletonHelperRef.current) skeletonHelperRef.current.visible = viewerPrefs.skeleton;
  }, [viewerPrefs.lighting, viewerPrefs.grid, viewerPrefs.shading, viewerPrefs.skeleton, viewerPrefs.auto_rotate, status]);

  // ------------------------------------------------------- ground alignment
  useEffect(() => {
    const group = alignmentGroupRef.current;
    if (!group) return;
    group.position.y = snapshot.groundAlignment.enabled
      ? snapshot.groundAlignment.offsetY
      : 0;
    group.updateMatrixWorld(true);
  }, [snapshot.groundAlignment.enabled, snapshot.groundAlignment.offsetY, status]);

  // ------------------------------------------------------- direct editing
  const samplePoseBase = (
    activeAnim: ArdyAnimation,
    item: ArdyConstraint
  ): { position: THREE.Vector3; quaternion: THREE.Quaternion } | null => {
    const activeClip = activeAnim.clip;
    const action = actionsRef.current.get(activeAnim.id);
    const mixer = mixerRef.current;
    const root = baseRootRef.current;
    if (!activeClip || !action || !mixer || !root) return null;
    if (!action.isRunning()) {
      action.reset();
      action.play();
      action.paused = true;
      activeClipIdRef.current = activeAnim.id;
    }
    const fps = activeClip.fps || snapshot.fps || 30;
    const sourceFrame = Math.max(0, item.clipFrame ?? item.startFrame);
    const maxFrame = Math.max(0, (activeClip.sourceDurationFrames || sourceFrame + 1) - 1);
    const previousTime = action.time;
    action.time = Math.min(sourceFrame, maxFrame) / fps;
    mixer.update(0);
    root.updateMatrixWorld(true);
    const bone = findBoneForConstraint(root, activeClip, item.track);
    if (!bone) {
      action.time = previousTime;
      mixer.update(0);
      root.updateMatrixWorld(true);
      return null;
    }
    const position = bone.getWorldPosition(new THREE.Vector3());
    const quaternion = bone.getWorldQuaternion(new THREE.Quaternion());
    const alignment = alignmentGroupRef.current;
    if (alignment) {
      alignment.updateMatrixWorld(true);
      alignment.worldToLocal(position);
    }
    action.time = previousTime;
    mixer.update(0);
    root.updateMatrixWorld(true);
    return { position, quaternion };
  };

  const resolveConstraintTransform = (
    activeAnim: ArdyAnimation,
    item: ArdyConstraint,
    handle: "start" | "end"
  ): {
    position: THREE.Vector3;
    quaternion: THREE.Quaternion;
    baseQuaternion: THREE.Quaternion;
  } | null => {
    if (item.track === "root2d") {
      const isEnd = item.kind === "interval" && handle === "end";
      const x = isEnd ? item.endX ?? item.x : item.x;
      const z = isEnd ? item.endZ ?? item.z : item.z;
      const heading = isEnd ? item.endHeading ?? item.heading : item.heading;
      const quaternion = new THREE.Quaternion().setFromAxisAngle(
        UP,
        THREE.MathUtils.degToRad(heading)
      );
      return {
        position: new THREE.Vector3(x, 0, z),
        quaternion,
        baseQuaternion: quaternion.clone(),
      };
    }
    const base = samplePoseBase(activeAnim, item);
    const stored = item.position;
    if (!base && !stored) return null;
    const baseQuaternion = base?.quaternion || new THREE.Quaternion();
    const position = stored
      ? new THREE.Vector3(stored[0], stored[1], stored[2])
      : (base as { position: THREE.Vector3 }).position.clone();
    const delta = item.rotation
      ? new THREE.Quaternion(
          item.rotation[0],
          item.rotation[1],
          item.rotation[2],
          item.rotation[3]
        )
      : new THREE.Quaternion();
    const quaternion = delta.multiply(baseQuaternion.clone()).normalize();
    return { position, quaternion, baseQuaternion };
  };

  const round = (value: number) => Math.round(value * 1000) / 1000;
  applyPivotRef.current = () => {
    const edit = activeEditRef.current;
    const pivot = pivotRef.current;
    if (!edit || !pivot) return;
    const state = ardyStore.getSnapshot();
    const activeAnim = activeAnimation(state);
    if (!activeAnim || activeAnim.id !== edit.animationId) return;
    const item = activeAnim.constraints.find((entry) => entry.id === edit.id);
    if (!item) return;
    if (item.track === "root2d") {
      pivot.position.y = 0;
      const x = round(pivot.position.x);
      const z = round(pivot.position.z);
      const heading = Math.round(
        THREE.MathUtils.radToDeg(
          new THREE.Euler().setFromQuaternion(pivot.quaternion, "YXZ").y
        ) * 10
      ) / 10;
      if (item.kind === "interval" && edit.handle === "end") {
        ardyStore.updateConstraint(
          item.id,
          { endX: x, endZ: z, endHeading: heading },
          activeAnim.id
        );
      } else {
        ardyStore.updateConstraint(
          item.id,
          { x, z, heading },
          activeAnim.id
        );
      }
      return;
    }
    const local = pivot.position.clone();
    const alignment = alignmentGroupRef.current;
    if (alignment) {
      alignment.updateMatrixWorld(true);
      alignment.worldToLocal(local);
    }
    const delta = pivot.quaternion
      .clone()
      .multiply(baseQuatRef.current.clone().invert())
      .normalize();
    ardyStore.updateConstraint(
      item.id,
      {
        position: [round(local.x), round(local.y), round(local.z)],
        rotation: [delta.x, delta.y, delta.z, delta.w],
      },
      activeAnim.id
    );
  };

  // ---------------------------------------------------------- constraint overlay
  useEffect(() => {
    const overlay = overlayRef.current;
    if (!overlay) return;
    for (const child of [...overlay.children]) {
      overlay.remove(child);
      const mesh = child as THREE.Mesh;
      if (mesh.geometry) mesh.geometry.dispose();
      const material = mesh.material as THREE.Material | THREE.Material[] | undefined;
      if (Array.isArray(material)) material.forEach((item) => item.dispose());
      else material?.dispose();
    }
    const height = modelHeightRef.current;
    const radius = Math.max(0.035, height * 0.032);
    const selectedId = snapshot.selection?.kind === "constraint" ? snapshot.selection.id : null;
    const rootPoints: { x: number; z: number; frame: number }[] = [];

    const addMarker = (
      position: THREE.Vector3,
      color: string,
      selected: boolean,
      constraintId: string,
      handle: "start" | "end" = "start"
    ) => {
      const geometry = new THREE.SphereGeometry(radius * (selected ? 1.25 : 1), 12, 10);
      const material = new THREE.MeshStandardMaterial({
        color: selected ? "#facc15" : color,
        emissive: selected ? "#facc15" : color,
        emissiveIntensity: selected ? 0.65 : 0.35,
        roughness: 0.45,
      });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.copy(position);
      mesh.userData.constraintId = constraintId;
      mesh.userData.handle = handle;
      overlay.add(mesh);
      if (selected) {
        const outline = new THREE.Mesh(
          new THREE.SphereGeometry(radius * 2.0, 16, 10),
          new THREE.MeshBasicMaterial({
            color: "#facc15",
            wireframe: true,
            transparent: true,
            opacity: 0.75,
          })
        );
        outline.position.copy(position);
        overlay.add(outline);
      }
    };

    const addLine = (
      points: [number, number][],
      color: string,
      selected: boolean
    ) => {
      if (points.length < 2) return;
      const geometry = new THREE.BufferGeometry().setFromPoints(
        points.map(([x, z]) => new THREE.Vector3(x, 0.02, z))
      );
      const material = new THREE.LineBasicMaterial({
        color: selected ? "#facc15" : color,
      });
      overlay.add(new THREE.Line(geometry, material));
    };

    for (const item of constraints) {
      const color = trackMeta(item.track).color;
      const selected = item.id === selectedId;
      if (item.track === "root2d") {
        if (item.kind === "interval") {
          addLine(
            [
              [item.x, item.z],
              [item.endX ?? item.x, item.endZ ?? item.z],
            ],
            color,
            selected
          );
          addMarker(
            new THREE.Vector3(item.x, radius * 0.8, item.z),
            color,
            selected,
            item.id,
            "start"
          );
          addMarker(
            new THREE.Vector3(item.endX ?? item.x, radius * 0.8, item.endZ ?? item.z),
            color,
            selected,
            item.id,
            "end"
          );
        } else {
          addMarker(
            new THREE.Vector3(item.x, radius * 0.8, item.z),
            color,
            selected,
            item.id,
            "start"
          );
          rootPoints.push({ x: item.x, z: item.z, frame: item.startFrame });
        }
        continue;
      }
      if (!animation) continue;
      const resolved = resolveConstraintTransform(animation, item, "start");
      if (!resolved) continue;
      const worldPosition = resolved.position.clone();
      const alignment = alignmentGroupRef.current;
      if (alignment) {
        alignment.updateMatrixWorld(true);
        alignment.localToWorld(worldPosition);
      }
      addMarker(worldPosition, color, selected, item.id, "start");
    }
    rootPoints.sort((a, b) => a.frame - b.frame);
    if (rootPoints.length > 1) {
      addLine(
        rootPoints.map((point) => [point.x, point.z]),
        trackMeta("root2d").color,
        false
      );
    }
    // Dependencies intentionally avoid the playhead so playback does not rebuild markers.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    constraints,
    snapshot.selection,
    animation?.id,
    animation?.clip?.artifactUrl,
    status,
    snapshot.groundAlignment.enabled,
    snapshot.groundAlignment.offsetY,
  ]);

  // ------------------------------------------- marker picking + direct drag
  useEffect(() => {
    const renderer = rendererRef.current;
    const camera = cameraRef.current;
    const overlay = overlayRef.current;
    if (!renderer || !camera || !overlay) return;
    const controls = controlsRef.current;
    let cleanupDrag: (() => void) | null = null;
    const clientToRay = (clientX: number, clientY: number) => {
      const rect = renderer.domElement.getBoundingClientRect();
      if (!rect.width || !rect.height) return null;
      const pointer = new THREE.Vector2(
        ((clientX - rect.left) / rect.width) * 2 - 1,
        -((clientY - rect.top) / rect.height) * 2 + 1
      );
      const raycaster = new THREE.Raycaster();
      raycaster.setFromCamera(pointer, camera);
      return raycaster;
    };
    const onPointerDown = (event: PointerEvent) => {
      if (event.button !== 0 || waypointMode || draggingRef.current) return;
      const state = ardyStore.getSnapshot();
      const current = activeAnimation(state);
      if (!current || animationIsBusy(current)) return;
      const raycaster = clientToRay(event.clientX, event.clientY);
      if (!raycaster) return;
      const hits = raycaster.intersectObjects(overlay.children, true);
      const hit = hits.find((entry) => entry.object.userData.constraintId);
      if (!hit) return;
      const id = String(hit.object.userData.constraintId);
      const handle: "start" | "end" =
        hit.object.userData.handle === "end" ? "end" : "start";
      gizmoRef.current?.detach();
      if (gizmoHelperRef.current) gizmoHelperRef.current.visible = false;
      ardyStore.select({ kind: "constraint", id, handle });
      const item = current.constraints.find((entry) => entry.id === id);
      if (!item) return;
      const resolved = resolveConstraintTransform(current, item, handle);
      if (!resolved) return;
      const worldPosition = resolved.position.clone();
      const alignment = alignmentGroupRef.current;
      if (item.track !== "root2d" && alignment) {
        alignment.updateMatrixWorld(true);
        alignment.localToWorld(worldPosition);
      }
      const planeNormal =
        item.track === "root2d"
          ? UP.clone()
          : camera.getWorldDirection(new THREE.Vector3()).negate();
      const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(
        planeNormal,
        worldPosition
      );
      const startHit = new THREE.Vector3();
      if (!raycaster.ray.intersectPlane(plane, startHit)) return;

      cleanupDrag?.();
      draggingRef.current = true;
      if (controls) controls.enabled = false;
      setDragging(true);
      const onMove = (moveEvent: PointerEvent) => {
        if (!draggingRef.current) return;
        const moveRay = clientToRay(moveEvent.clientX, moveEvent.clientY);
        if (!moveRay) return;
        const point = new THREE.Vector3();
        if (!moveRay.ray.intersectPlane(plane, point)) return;
        const moved = point.sub(startHit).add(worldPosition);
        if (item.track === "root2d") {
          moved.y = 0;
          let x = moved.x;
          let z = moved.z;
          if (snapEnabled) {
            x = Math.round(x * 10) / 10;
            z = Math.round(z * 10) / 10;
          }
          if (item.kind === "interval" && handle === "end") {
            ardyStore.updateConstraint(
              item.id,
              { endX: x, endZ: z },
              current.id
            );
          } else {
            ardyStore.updateConstraint(item.id, { x, z }, current.id);
          }
          return;
        }
        const local = moved.clone();
        if (alignment) {
          alignment.updateMatrixWorld(true);
          alignment.worldToLocal(local);
        }
        if (snapEnabled) {
          local.x = Math.round(local.x * 10) / 10;
          local.y = Math.round(local.y * 10) / 10;
          local.z = Math.round(local.z * 10) / 10;
        }
        ardyStore.updateConstraint(
          item.id,
          { position: [local.x, local.y, local.z] },
          current.id
        );
      };
      const finish = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", finish);
        window.removeEventListener("pointercancel", finish);
        if (controls) controls.enabled = true;
        draggingRef.current = false;
        setDragging(false);
        cleanupDrag = null;
      };
      cleanupDrag = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", finish);
        window.removeEventListener("pointercancel", finish);
        if (controls) controls.enabled = true;
        draggingRef.current = false;
        setDragging(false);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", finish);
      window.addEventListener("pointercancel", finish);
    };
    renderer.domElement.addEventListener("pointerdown", onPointerDown);
    return () => {
      renderer.domElement.removeEventListener("pointerdown", onPointerDown);
      cleanupDrag?.();
    };
  }, [waypointMode, status, animation?.id, snapEnabled]);

  // ------------------------------------------------------ transform gizmo
  const selectedConstraint =
    snapshot.selection?.kind === "constraint" && animation
      ? animation.constraints.find((item) => item.id === snapshot.selection?.id) || null
      : null;
  const selectedHandle: "start" | "end" =
    snapshot.selection?.kind === "constraint" && snapshot.selection.handle === "end"
      ? "end"
      : "start";
  const selectionKey = `${snapshot.selection?.kind || ""}:${
    snapshot.selection?.id || ""
  }:${selectedHandle}`;

  useEffect(() => {
    const gizmo = gizmoRef.current;
    const pivot = pivotRef.current;
    const helper = gizmoHelperRef.current;
    if (!gizmo || !pivot || !helper) return;
    const state = ardyStore.getSnapshot();
    const current = activeAnimation(state);
    const selection = state.selection;
    const resetGizmo = () => {
      gizmo.detach();
      helper.visible = false;
      activeEditRef.current = null;
    };
    if (
      draggingRef.current ||
      !current ||
      !selection ||
      selection.kind !== "constraint" ||
      animationIsBusy(current) ||
      waypointMode ||
      status !== "ready"
    ) {
      if (!draggingRef.current) resetGizmo();
      return;
    }
    const item = current.constraints.find((entry) => entry.id === selection.id);
    if (!item) {
      resetGizmo();
      return;
    }
    const handle: "start" | "end" =
      selection.handle === "end" && item.kind === "interval" ? "end" : "start";
    const resolved = resolveConstraintTransform(current, item, handle);
    if (!resolved) {
      resetGizmo();
      return;
    }
    const worldPosition = resolved.position.clone();
    if (item.track !== "root2d") {
      const alignment = alignmentGroupRef.current;
      if (alignment) {
        alignment.updateMatrixWorld(true);
        alignment.localToWorld(worldPosition);
      }
    }
    pivot.position.copy(worldPosition);
    pivot.quaternion.copy(resolved.quaternion);
    pivot.scale.set(1, 1, 1);
    pivot.updateMatrixWorld(true);
    baseQuatRef.current.copy(resolved.baseQuaternion);
    activeEditRef.current = {
      id: item.id,
      animationId: current.id,
      handle,
      track: item.track,
      kind: item.kind,
    };
    gizmo.attach(pivot);
    gizmo.setMode(transformMode);
    gizmo.setSpace("world");
    gizmo.setTranslationSnap(snapEnabled ? 0.1 : null);
    gizmo.setRotationSnap(snapEnabled ? Math.PI / 12 : null);
    if (item.track === "root2d") {
      if (transformMode === "translate") {
        gizmo.showX = true;
        gizmo.showY = false;
        gizmo.showZ = true;
      } else {
        gizmo.showX = false;
        gizmo.showY = true;
        gizmo.showZ = false;
      }
    } else {
      gizmo.showX = true;
      gizmo.showY = true;
      gizmo.showZ = true;
    }
    helper.visible = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    selectionKey,
    animation?.id,
    animation?.clip?.artifactUrl,
    status,
    waypointMode,
    transformMode,
    snapEnabled,
    dragging,
    snapshot.groundAlignment.enabled,
    snapshot.groundAlignment.offsetY,
    selectedConstraint?.x,
    selectedConstraint?.z,
    selectedConstraint?.heading,
    selectedConstraint?.endX,
    selectedConstraint?.endZ,
    selectedConstraint?.endHeading,
    selectedConstraint?.position?.[0],
    selectedConstraint?.position?.[1],
    selectedConstraint?.position?.[2],
    selectedConstraint?.rotation?.[0],
    selectedConstraint?.rotation?.[1],
    selectedConstraint?.rotation?.[2],
    selectedConstraint?.rotation?.[3],
  ]);

  // ----------------------------------------------------------- waypoint picking
  const addWaypointFromPointer = (clientX: number, clientY: number) => {
    const mount = mountRef.current;
    const camera = cameraRef.current;
    if (!mount || !camera) return;
    const rect = mount.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const pointer = new THREE.Vector2(
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1
    );
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(pointer, camera);
    const point = new THREE.Vector3();
    const hit = raycaster.ray.intersectPlane(
      new THREE.Plane(new THREE.Vector3(0, 1, 0), 0),
      point
    );
    if (!hit) return;
    const state = ardyStore.getSnapshot();
    const current = activeAnimation(state);
    if (!current || animationIsBusy(current)) return;
    ardyStore.addConstraint(
      {
        track: "root2d",
        kind: "keyframe",
        startFrame: current.playheadFrame,
        x: Math.round(point.x * 100) / 100,
        z: Math.round(point.z * 100) / 100,
        heading: 0,
      },
      current.id
    );
  };

  const frameModel = () => {
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    const root = baseRootRef.current;
    if (!camera || !controls || !root) return;
    const box = new THREE.Box3().setFromObject(root);
    frameObject(camera, controls, box, new THREE.Vector3(0.7, 0.55, 0.7), 1.55);
  };

  const promptText = activePromptAt(animation, animation?.playheadFrame ?? 0);

  return (
    <div
      className={`ardy-viewport${waypointMode ? " is-waypoint" : ""}`}
      onPointerDown={(event) => {
        if (!waypointMode || event.button !== 0) return;
        pointerStartRef.current = { x: event.clientX, y: event.clientY };
      }}
      onPointerUp={(event) => {
        if (!waypointMode || event.button !== 0) return;
        const start = pointerStartRef.current;
        pointerStartRef.current = null;
        if (!start) return;
        if (Math.hypot(event.clientX - start.x, event.clientY - start.y) > 5) return;
        addWaypointFromPointer(event.clientX, event.clientY);
      }}
    >
      <div ref={mountRef} className="ardy-canvas" />

      {status === "empty" && (
        <div className="ardy-stage-empty">
          <p>{t("Upload a rigged model to preview it here.")}</p>
        </div>
      )}
      {status === "loading" && (
        <div className="ardy-stage-overlay">
          <span className="spinner large" />
          <span>{t("Loading preview…")}</span>
        </div>
      )}
      {status === "error" && (
        <div className="ardy-stage-overlay error">
          <p>{errorText || t("Could not load the model.")}</p>
        </div>
      )}

      {promptText && (
        <div
          className="ardy-prompt-overlay"
          style={{ color: promptText.color }}
          title={promptText.text}
        >
          {promptText.text || t("empty prompt")}
        </div>
      )}

      {selectedConstraint && !activeBusy && status === "ready" && (
        <div className="ardy-edit-toolbar" role="toolbar" aria-label={t("Edit constraint")}>
          <button
            type="button"
            className={`btn subtle small${transformMode === "translate" ? " active" : ""}`}
            aria-pressed={transformMode === "translate"}
            title={t("Move marker")}
            onClick={() => setTransformMode("translate")}
          >
            <Move size={13} /> {t("Move")}
          </button>
          <button
            type="button"
            className={`btn subtle small${transformMode === "rotate" ? " active" : ""}`}
            aria-pressed={transformMode === "rotate"}
            title={t("Rotate marker")}
            onClick={() => setTransformMode("rotate")}
          >
            <RotateCw size={13} /> {t("Rotate")}
          </button>
          <button
            type="button"
            className={`btn subtle small${snapEnabled ? " active" : ""}`}
            aria-pressed={snapEnabled}
            title={t("Snap to 0.1 m and 15°")}
            onClick={() => setSnapEnabled((value) => !value)}
          >
            <Magnet size={13} /> {t("Snap")}
          </button>
        </div>
      )}

      {status === "ready" && (
        <div className="viewer-corner-cluster ardy-corner-cluster">
          <OrientationGizmo
            getCamera={() => cameraRef.current}
            onSnap={(axis: ViewAxis) =>
              animateCameraSnap(cameraRef.current, controlsRef.current, axis)
            }
            onOrbit={(dx, dy) => orbitCameraBy(controlsRef.current, dx, dy)}
            onZoom={(delta) => zoomCameraBy(cameraRef.current, controlsRef.current, delta)}
            onReset={frameModel}
          />
          <ViewerControlRail>
            <RailButton title={t("Frame model")} onClick={frameModel}>
              <Scan />
            </RailButton>
            <RailButton
              title={t("Auto rotate")}
              active={viewerPrefs.auto_rotate}
              onClick={() => setViewerPref("auto_rotate", !viewerPrefs.auto_rotate)}
            >
              <RotateCw size={14} />
            </RailButton>
            <RailButton
              title={t("Grid")}
              active={viewerPrefs.grid}
              onClick={() => setViewerPref("grid", !viewerPrefs.grid)}
            >
              <Grid3x3 />
            </RailButton>
            {hasSkeleton && (
              <RailButton
                title={t("Skeleton")}
                active={viewerPrefs.skeleton}
                onClick={() => setViewerPref("skeleton", !viewerPrefs.skeleton)}
              >
                <Bone size={14} />
              </RailButton>
            )}
            <RailButton
              title={t("Lighting")}
              onClick={() => {
                const order = ["studio", "neutral", "contrast"] as const;
                const next = order[(order.indexOf(viewerPrefs.lighting) + 1) % order.length];
                setViewerPref("lighting", next);
              }}
            >
              <Sun />
            </RailButton>
            <RailButton
              title={t("Reset camera")}
              onClick={frameModel}
            >
              <RailGlyph>Rt</RailGlyph>
            </RailButton>
          </ViewerControlRail>
        </div>
      )}

      <div className="ardy-viewport-status">
        <span>{targetName || t("Target model")}</span>
        {waypointMode && <span className="ardy-status-tip">{t("Click the ground to add a waypoint")}</span>}
      </div>
    </div>
  );
}
