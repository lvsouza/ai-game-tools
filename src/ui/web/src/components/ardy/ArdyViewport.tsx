import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { FBXLoader } from "three/examples/jsm/loaders/FBXLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { Bone, Grid3x3, RotateCw, Scan, Sun } from "lucide-react";
import { useWorkspace } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import { activeAnimation, activePromptAt, animationIsBusy } from "../../ardy/timeline";
import { trackMeta, type ArdyClip } from "../../ardy/types";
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
  return found || animations[0];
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
  const baseRootRef = useRef<THREE.Object3D | null>(null);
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
          scene.remove(baseRootRef.current);
          disposeObjectTree(baseRootRef.current);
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
        scene.add(root);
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
        const height = box.getSize(new THREE.Vector3()).y || 1.7;
        modelHeightRef.current = Math.max(0.5, height);
        frameObject(camera, controls, box, new THREE.Vector3(0.7, 0.55, 0.7), 1.55);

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

    const addMarker = (x: number, z: number, color: string, selected: boolean) => {
      const geometry = new THREE.SphereGeometry(radius * (selected ? 1.25 : 1), 12, 10);
      const material = new THREE.MeshStandardMaterial({
        color: selected ? "#facc15" : color,
        emissive: selected ? "#facc15" : color,
        emissiveIntensity: selected ? 0.65 : 0.35,
        roughness: 0.45,
      });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.set(x, radius * 0.8, z);
      overlay.add(mesh);
      if (selected) {
        const ring = new THREE.Mesh(
          new THREE.RingGeometry(radius * 1.6, radius * 2.1, 24),
          new THREE.MeshBasicMaterial({ color: "#facc15", side: THREE.DoubleSide })
        );
        ring.rotation.x = -Math.PI / 2;
        ring.position.set(x, 0.015, z);
        overlay.add(ring);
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
      if (item.track !== "root2d") continue;
      const color = trackMeta(item.track).color;
      const selected = item.id === selectedId;
      if (item.kind === "interval") {
        addLine(
          [
            [item.x, item.z],
            [item.endX ?? item.x, item.endZ ?? item.z],
          ],
          color,
          selected
        );
        addMarker(item.x, item.z, color, selected);
        addMarker(item.endX ?? item.x, item.endZ ?? item.z, color, selected);
      } else {
        addMarker(item.x, item.z, color, selected);
        rootPoints.push({ x: item.x, z: item.z, frame: item.startFrame });
      }
    }
    rootPoints.sort((a, b) => a.frame - b.frame);
    if (rootPoints.length > 1) {
      addLine(
        rootPoints.map((point) => [point.x, point.z]),
        trackMeta("root2d").color,
        false
      );
    }
  }, [constraints, snapshot.selection, animation?.id, status]);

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
