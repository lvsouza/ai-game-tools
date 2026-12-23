import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { animatedBoneNames, createSkeletonHelper } from "../utils/skeleton";
import { useWorkspace } from "../state/store";
import { Bone, Box, Columns2, Grid3x3, Pause, Play, RotateCw, Scan, Sun } from "lucide-react";
import { OrientationGizmo } from "./OrientationGizmo";
import {
  RailButton,
  RailDivider,
  RailGlyph,
  ViewerControlRail,
} from "./ViewerControlRail";
import {
  animateCameraSnap,
  orbitCameraBy,
  zoomCameraBy,
  type ViewAxis,
} from "./canvas/viewerNavigation";
import {
  applySceneGrid,
  applySceneLighting,
  applyShadingMode,
  frameObject,
} from "./canvas/viewerStage";

function prepareMesh(object: THREE.Object3D) {
  const mesh = object as THREE.Mesh;
  if (!mesh.isMesh || !mesh.geometry) return;
  if (!mesh.geometry.attributes.normal) mesh.geometry.computeVertexNormals();
  const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
  for (const material of materials) {
    const standard = material as THREE.MeshStandardMaterial | undefined;
    if (!standard || standard.map) continue;
    if (standard.metalness !== undefined) {
      standard.metalness = 0;
      standard.roughness = 0.9;
      standard.side = THREE.DoubleSide;
      standard.needsUpdate = true;
    }
  }
}

function countTriangles(root: THREE.Object3D | null) {
  let tri = 0;
  root?.traverse((object) => {
    const geometry = (object as THREE.Mesh).geometry as THREE.BufferGeometry | undefined;
    if (!geometry) return;
    const position = geometry.attributes.position;
    tri += geometry.index ? geometry.index.count / 3 : position ? position.count / 3 : 0;
  });
  return Math.round(tri);
}

export interface Model3DViewerProps {
  url: string;
  name: string;
  compareUrl?: string;
  compareName?: string;
  chromeless?: boolean;
}

type CompareMode = "side" | "a" | "b";

export function Model3DViewer({
  url,
  name,
  compareUrl,
  compareName,
  chromeless,
}: Model3DViewerProps) {
  const { viewerPrefs, setViewerPref, t } = useWorkspace();
  const mountRef = useRef<HTMLDivElement | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | THREE.OrthographicCamera | null>(null);
  const perspRef = useRef<THREE.PerspectiveCamera | null>(null);
  const orthoRef = useRef<THREE.OrthographicCamera | null>(null);
  const rootRef = useRef<THREE.Object3D | null>(null);
  const compareRootRef = useRef<THREE.Object3D | null>(null);
  const basePositionsRef = useRef<Map<THREE.Object3D, THREE.Vector3>>(new Map());
  const helpersRef = useRef<THREE.SkeletonHelper[]>([]);
  const mixerRef = useRef<THREE.AnimationMixer | null>(null);
  const actionsRef = useRef<Map<string, THREE.AnimationAction>>(new Map());
  const activeClipRef = useRef<string | null>(null);
  const playingRef = useRef(true);
  const prefsRef = useRef(viewerPrefs);
  prefsRef.current = viewerPrefs;

  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [errorText, setErrorText] = useState("");
  const [triangles, setTriangles] = useState<number | null>(null);
  const [hasSkin, setHasSkin] = useState(false);
  const [clips, setClips] = useState<string[]>([]);
  const [activeClip, setActiveClip] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [compareOn, setCompareOn] = useState(false);
  const [compareMode, setCompareMode] = useState<CompareMode>("side");

  const syncSkeletonVisibility = () => {
    const activeCompare = compareOn && Boolean(compareRootRef.current);
    helpersRef.current.forEach((helper) => {
      const role = helper.userData.skeletonRole as "main" | "compare" | undefined;
      if (role === "compare") {
        helper.visible =
          prefsRef.current.skeleton && activeCompare && compareMode !== "a";
      } else {
        helper.visible =
          prefsRef.current.skeleton && !(activeCompare && compareMode === "b");
      }
    });
  };

  const applyViewerPrefs = () => {
    const scene = sceneRef.current;
    if (!scene) return;
    applySceneLighting(scene, prefsRef.current.lighting);
    applySceneGrid(scene, prefsRef.current.grid);
    applyShadingMode(rootRef.current, prefsRef.current.shading);
    applyShadingMode(compareRootRef.current, prefsRef.current.shading);
    syncSkeletonVisibility();
    if (controlsRef.current) {
      controlsRef.current.autoRotate = prefsRef.current.auto_rotate;
    }
  };

  useEffect(() => {
    applyViewerPrefs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewerPrefs.auto_rotate, viewerPrefs.skeleton, viewerPrefs.grid, viewerPrefs.lighting, viewerPrefs.shading, hasSkin, compareOn, compareMode]);

  useEffect(() => {
    const p = perspRef.current;
    const o = orthoRef.current;
    const controls = controlsRef.current;
    if (!p || !o || !controls) return;
    const current = cameraRef.current || p;
    const next = viewerPrefs.projection === "orthographic" ? o : p;
    if (current !== next) {
      next.position.copy(current.position);
      next.quaternion.copy(current.quaternion);
      next.up.copy(current.up);
      if (next === o) {
        const aspect = current instanceof THREE.PerspectiveCamera ? current.aspect : 1;
        o.userData.aspect = aspect;
      } else {
        p.aspect = (o.userData.aspect as number) || 1;
        p.updateProjectionMatrix();
      }
      controls.object = next;
      controls.update();
      cameraRef.current = next;
    }
  }, [viewerPrefs.projection]);

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;

    setStatus("loading");
    setHasSkin(false);
    setTriangles(null);
    setClips([]);
    setActiveClip(null);
    setPlaying(false);
    setCompareOn(false);
    playingRef.current = true;

    const width = mount.clientWidth || 600;
    const height = mount.clientHeight || 400;
    const scene = new THREE.Scene();
    sceneRef.current = scene;

    const persp = new THREE.PerspectiveCamera(45, width / height, 0.01, 2000);
    persp.position.set(2.2, 1.6, 2.2);
    const ortho = new THREE.OrthographicCamera(-2, 2, 2, -2, 0.01, 2000);
    ortho.userData.aspect = width / height;
    ortho.position.copy(persp.position);
    perspRef.current = persp;
    orthoRef.current = ortho;
    cameraRef.current = prefsRef.current.projection === "orthographic" ? ortho : persp;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (error) {
      setStatus("error");
      setErrorText(
        t(
          "WebGL is unavailable in this browser{detail}. Download the file to inspect it in another viewer.",
          { detail: error instanceof Error ? ` (${error.message})` : "" }
        )
      );
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    mount.appendChild(renderer.domElement);

    const pmrem = new THREE.PMREMGenerator(renderer);
    const environmentTarget = pmrem.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = environmentTarget.texture;

    const controls = new OrbitControls(cameraRef.current, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = prefsRef.current.auto_rotate;
    controls.autoRotateSpeed = 1.6;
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

    const grid = new THREE.GridHelper(10, 20, 0x2a3142, 0x171d2a);
    grid.position.y = -0.001;
    grid.userData.stageGrid = true;
    scene.add(grid);
    applySceneLighting(scene, prefsRef.current.lighting);
    applySceneGrid(scene, prefsRef.current.grid);

    let disposed = false;
    const loader = new GLTFLoader();
    const loadOne = (modelUrl: string) => loader.loadAsync(modelUrl);

    (async () => {
      try {
        const [gltf, compareGltf] = await Promise.all([
          loadOne(url),
          compareUrl ? loadOne(compareUrl) : Promise.resolve(null),
        ]);
        if (disposed) return;

        const root = gltf.scene;
        rootRef.current = root;
        basePositionsRef.current.set(root, root.position.clone());
        root.traverse(prepareMesh);
        scene.add(root);
        applyShadingMode(root, prefsRef.current.shading);

        if (compareGltf) {
          const compareRoot = compareGltf.scene;
          compareRootRef.current = compareRoot;
          basePositionsRef.current.set(compareRoot, compareRoot.position.clone());
          compareRoot.traverse(prepareMesh);
          compareRoot.visible = false;
          scene.add(compareRoot);
          applyShadingMode(compareRoot, prefsRef.current.shading);
        }

        if (gltf.animations.length > 0) {
          const mixer = new THREE.AnimationMixer(root);
          const actions = new Map<string, THREE.AnimationAction>();
          gltf.animations.forEach((clip, index) => {
            const baseName = clip.name || t("Clip {index}", { index: index + 1 });
            const keyName = actions.has(baseName) ? `${baseName} (${index + 1})` : baseName;
            actions.set(keyName, mixer.clipAction(clip));
          });
          mixerRef.current = mixer;
          actionsRef.current = actions;
          const firstKey = Array.from(actions.keys())[0] ?? null;
          activeClipRef.current = firstKey;
          if (firstKey) actions.get(firstKey)?.reset().play();
          setClips(Array.from(actions.keys()));
          setActiveClip(firstKey);
          setPlaying(firstKey !== null);
          playingRef.current = firstKey !== null;
        }

        const animatedBones = animatedBoneNames(root, gltf.animations);
        const compareAnimated = compareGltf && compareRootRef.current
          ? animatedBoneNames(compareRootRef.current, compareGltf.animations)
          : undefined;
        const helpers: THREE.SkeletonHelper[] = [];
        const addHelper = (
          target: THREE.Object3D,
          role: "main" | "compare",
          allowed?: ReadonlySet<string>
        ) => {
          const helper = createSkeletonHelper(target, allowed);
          if (helper.bones.length > 0) {
            helper.userData.skeletonRole = role;
            helper.visible = role === "main" ? prefsRef.current.skeleton : false;
            helper.renderOrder = 999;
            (helper.material as THREE.LineBasicMaterial).linewidth = 2;
            helpers.push(helper);
            scene.add(helper);
          } else {
            helper.geometry.dispose();
            (helper.material as THREE.Material).dispose();
          }
        };
        addHelper(root, "main", animatedBones);
        if (compareRootRef.current) addHelper(compareRootRef.current, "compare", compareAnimated);
        helpersRef.current = helpers;
        setHasSkin(helpers.length > 0);

        const box = new THREE.Box3().setFromObject(root);
        frameObject(cameraRef.current || persp, controls, box, new THREE.Vector3(0.7, 0.55, 0.7), 1.6);
        setTriangles(countTriangles(root));
        setStatus("ready");
      } catch (error) {
        if (disposed) return;
        console.error("3D viewer:", error);
        setErrorText(
          t("Could not load the model in the viewer. The download is still available.")
        );
        setStatus("error");
      }
    })();

    const resize = () => {
      const w = mount.clientWidth;
      const h = mount.clientHeight;
      if (w === 0 || h === 0) return;
      persp.aspect = w / h;
      persp.updateProjectionMatrix();
      ortho.userData.aspect = w / h;
      renderer.setSize(w, h);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(mount);

    const clock = new THREE.Clock();
    let raf = 0;
    const animate = () => {
      raf = requestAnimationFrame(animate);
      const delta = Math.min(clock.getDelta(), 0.1);
      controls.update();
      const activeCamera = cameraRef.current || persp;
      if (activeCamera === ortho) {
        const distance = ortho.position.distanceTo(controls.target) || 3;
        const halfH = Math.max(0.02, distance * Math.tan((22.5 * Math.PI) / 180));
        const aspect = (ortho.userData.aspect as number) || persp.aspect || 1;
        ortho.left = -halfH * aspect;
        ortho.right = halfH * aspect;
        ortho.top = halfH;
        ortho.bottom = -halfH;
        ortho.updateProjectionMatrix();
      }
      if (playingRef.current) mixerRef.current?.update(delta);
      renderer.render(scene, activeCamera);
    };
    animate();

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      observer.disconnect();
      controls.dispose();
      const mixer = mixerRef.current;
      if (mixer) {
        mixer.stopAllAction();
        if (rootRef.current) mixer.uncacheRoot(rootRef.current);
      }
      mixerRef.current = null;
      actionsRef.current.clear();
      activeClipRef.current = null;
      environmentTarget.dispose();
      pmrem.dispose();
      renderer.dispose();
      [rootRef.current, compareRootRef.current].forEach((root) => {
        root?.traverse((object) => {
          const mesh = object as THREE.Mesh;
          if (mesh.geometry) mesh.geometry.dispose();
          const material = mesh.material as THREE.Material | THREE.Material[] | undefined;
          if (Array.isArray(material)) material.forEach((item) => item.dispose());
          else material?.dispose();
        });
      });
      helpersRef.current.forEach((helper) => {
        helper.geometry.dispose();
        (helper.material as THREE.Material).dispose();
        helper.removeFromParent();
      });
      rootRef.current = null;
      compareRootRef.current = null;
      basePositionsRef.current.clear();
      helpersRef.current = [];
      controlsRef.current = null;
      sceneRef.current = null;
      cameraRef.current = null;
      perspRef.current = null;
      orthoRef.current = null;
      if (renderer.domElement.parentElement === mount) {
        mount.removeChild(renderer.domElement);
      }
    };
  }, [url, compareUrl]);

  const visibleRoots = () => {
    const roots: THREE.Object3D[] = [];
    if (rootRef.current?.visible) roots.push(rootRef.current);
    if (compareRootRef.current?.visible) roots.push(compareRootRef.current);
    return roots;
  };

  useEffect(() => {
    const root = rootRef.current;
    const compareRoot = compareRootRef.current;
    if (!root) return;
    const baseRoot = basePositionsRef.current.get(root);
    const baseCompare = compareRoot ? basePositionsRef.current.get(compareRoot) : null;
    if (baseRoot) root.position.copy(baseRoot);
    if (compareRoot && baseCompare) compareRoot.position.copy(baseCompare);

    const activeCompare = compareOn && compareRoot;
    if (root && compareRoot) {
      root.visible = !(activeCompare && compareMode === "b");
      compareRoot.visible = Boolean(activeCompare && compareMode !== "a");
      if (activeCompare && compareMode === "side") {
        const boxA = new THREE.Box3().setFromObject(root);
        const boxB = new THREE.Box3().setFromObject(compareRoot);
        const sizeA = boxA.getSize(new THREE.Vector3());
        const sizeB = boxB.getSize(new THREE.Vector3());
        const centerA = boxA.getCenter(new THREE.Vector3());
        const centerB = boxB.getCenter(new THREE.Vector3());
        const gap = Math.max(sizeA.x, sizeB.x, sizeA.z, sizeB.z) * 0.32 + 0.12;
        const total = sizeA.x + gap + sizeB.x;
        const targetA = -total / 2 + sizeA.x / 2;
        const targetB = total / 2 - sizeB.x / 2;
        if (baseRoot) root.position.x += targetA - centerA.x;
        if (baseCompare) compareRoot.position.x += targetB - centerB.x;
      }
    }
    syncSkeletonVisibility();

    const scene = sceneRef.current;
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!scene || !camera || !controls) return;
    const box = new THREE.Box3();
    visibleRoots().forEach((item) => box.expandByObject(item));
    if (!box.isEmpty()) frameObject(camera, controls, box, new THREE.Vector3(0.7, 0.55, 0.7), 1.7);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [compareOn, compareMode]);

  const togglePlayback = () => {
    const next = !playing;
    playingRef.current = next;
    setPlaying(next);
  };

  const selectClip = (key: string) => {
    const actions = actionsRef.current;
    const next = actions.get(key);
    if (!next) return;
    const previousKey = activeClipRef.current;
    if (previousKey && previousKey !== key) actions.get(previousKey)?.stop();
    next.reset().play();
    activeClipRef.current = key;
    playingRef.current = true;
    setActiveClip(key);
    setPlaying(true);
  };

  const frameCurrent = (direction?: THREE.Vector3) => {
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!camera || !controls) return;
    const box = new THREE.Box3();
    visibleRoots().forEach((item) => box.expandByObject(item));
    frameObject(
      camera,
      controls,
      box,
      direction || new THREE.Vector3(0.7, 0.55, 0.7),
      direction ? 1.8 : 1.7
    );
  };

  const cycleLighting = () => {
    const order = ["studio", "neutral", "contrast"] as const;
    const next = order[(order.indexOf(viewerPrefs.lighting) + 1) % order.length];
    setViewerPref("lighting", next);
  };

  const lightingLabel = {
    studio: t("Studio"),
    neutral: t("Neutral"),
    contrast: t("Contrast"),
  }[viewerPrefs.lighting];

  return (
    <div className={`viewer3d${chromeless ? " chromeless" : ""}`}>
      <div ref={mountRef} style={{ width: "100%", height: "100%" }} />
      {status === "loading" && (
        <div className="empty-state viewer3d-overlay">
          <span className="spinner large" style={{ color: "var(--accent-2)" }} />
          <span>{t("Loading model…")}</span>
        </div>
      )}
      {status === "error" && (
        <div className="empty-state viewer3d-overlay">
          <Box size={30} />
          <span style={{ maxWidth: 320 }}>{errorText}</span>
        </div>
      )}
      {status === "ready" && !chromeless && (
        <>
          <div className="viewer-corner-cluster">
            <OrientationGizmo
              getCamera={() => cameraRef.current}
              onSnap={(axis: ViewAxis) =>
                animateCameraSnap(cameraRef.current, controlsRef.current, axis)
              }
              onOrbit={(dx, dy) => orbitCameraBy(controlsRef.current, dx, dy)}
              onZoom={(delta) => zoomCameraBy(cameraRef.current, controlsRef.current, delta)}
              onReset={() => frameCurrent()}
            />
            <ViewerControlRail>
              <RailButton title={t("Frame model")} onClick={() => frameCurrent()}>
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
                title={
                  viewerPrefs.projection === "perspective"
                    ? t("Use orthographic projection")
                    : t("Use perspective projection")
                }
                active={viewerPrefs.projection === "orthographic"}
                onClick={() =>
                  setViewerPref(
                    "projection",
                    viewerPrefs.projection === "perspective" ? "orthographic" : "perspective"
                  )
                }
              >
                <RailGlyph>{viewerPrefs.projection === "perspective" ? "P" : "O"}</RailGlyph>
              </RailButton>
              <RailDivider />
              <RailButton
                title={t("Textured")}
                active={viewerPrefs.shading === "textured"}
                onClick={() => setViewerPref("shading", "textured")}
              >
                <RailGlyph>Tx</RailGlyph>
              </RailButton>
              <RailButton
                title={t("Clay / neutral")}
                active={viewerPrefs.shading === "clay"}
                onClick={() => setViewerPref("shading", "clay")}
              >
                <RailGlyph>Cl</RailGlyph>
              </RailButton>
              <RailButton
                title="Wireframe"
                active={viewerPrefs.shading === "wireframe"}
                onClick={() => setViewerPref("shading", "wireframe")}
              >
                <Box size={14} />
              </RailButton>
              <RailDivider />
              <RailButton
                title={t("Grid")}
                active={viewerPrefs.grid}
                onClick={() => setViewerPref("grid", !viewerPrefs.grid)}
              >
                <Grid3x3 />
              </RailButton>
              {hasSkin && (
                <RailButton
                  title={t("Show skeleton")}
                  active={viewerPrefs.skeleton}
                  onClick={() => setViewerPref("skeleton", !viewerPrefs.skeleton)}
                >
                  <Bone size={14} />
                </RailButton>
              )}
              <RailButton title={t("Lighting: {mode}", { mode: lightingLabel })} onClick={cycleLighting}>
                <Sun />
              </RailButton>
              {clips.length > 0 && (
                <RailButton
                  title={playing ? t("Pause animation") : t("Play animation")}
                  active={playing}
                  onClick={togglePlayback}
                >
                  {playing ? <Pause size={14} /> : <Play size={14} />}
                </RailButton>
              )}
              {compareUrl && (
                <>
                  <RailDivider />
                  <RailButton
                    title={t("Compare with source")}
                    active={compareOn}
                    onClick={() => setCompareOn((value) => !value)}
                  >
                    <Columns2 />
                  </RailButton>
                  {compareOn && (
                    <>
                      <RailButton
                        title={t("Side by side")}
                        active={compareMode === "side"}
                        onClick={() => setCompareMode("side")}
                      >
                        <RailGlyph>AB</RailGlyph>
                      </RailButton>
                      <RailButton
                        title={t("Show before: {name}", { name: compareName || t("source") })}
                        active={compareMode === "a"}
                        onClick={() => setCompareMode("a")}
                      >
                        <RailGlyph>A</RailGlyph>
                      </RailButton>
                      <RailButton
                        title={t("Show after: {name}", { name })}
                        active={compareMode === "b"}
                        onClick={() => setCompareMode("b")}
                      >
                        <RailGlyph>B</RailGlyph>
                      </RailButton>
                    </>
                  )}
                </>
              )}
            </ViewerControlRail>
          </div>

          <div className="viewer-status">
            <span>{name}</span>
            {clips.length > 1 && activeClip && (
              <select
                className="clip-select"
                value={activeClip}
                onChange={(event) => selectClip(event.target.value)}
                title={t("Animation clip")}
                aria-label={t("Animation clip")}
              >
                {clips.map((clip) => (
                  <option key={clip} value={clip}>
                    {clip}
                  </option>
                ))}
              </select>
            )}
            {clips.length === 1 && activeClip && (
              <>
                <span className="status-sep">·</span>
                <span>{activeClip}</span>
              </>
            )}
            {triangles !== null && (
              <>
                <span className="status-sep">·</span>
                <span>{triangles.toLocaleString("pt-BR")} faces</span>
              </>
            )}
            {compareOn && compareUrl && (
              <>
                <span className="status-sep">·</span>
                <span>
                  {compareMode === "side"
                    ? t("A: {a} / B: {b}", { a: compareName || t("source"), b: name })
                    : compareMode === "a"
                      ? t("A: {a}", { a: compareName || t("source") })
                      : t("B: {b}", { b: name })}
                </span>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}
