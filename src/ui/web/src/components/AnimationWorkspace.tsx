import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { TransformControls } from "three/examples/jsm/controls/TransformControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { animationEngine } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { useWorkspace } from "../state/store";
import { Bone, Box, Grid3x3, Pause, PersonStanding, Play, RotateCw, Scan, Sun } from "lucide-react";
import { OrientationGizmo } from "./OrientationGizmo";
import {
  RailButton,
  RailDivider,
  RailGlyph,
  ViewerControlRail,
} from "./ViewerControlRail";
import { AssetLoadingStage } from "./canvas/LoadingStage";
import { applySceneGrid, applySceneLighting, applyShadingMode } from "./canvas/viewerStage";
import {
  animateCameraSnap,
  orbitCameraBy,
  zoomCameraBy,
  type ViewAxis,
} from "./canvas/viewerNavigation";

/**
 * Animation tool viewport: renders the engine scene (rig clone + mixer) with a
 * timeline to preview and switch between clips.
 */
export function AnimationWorkspace() {
  const state = useAnimationState();
  const { viewerPrefs, setViewerPref, t } = useWorkspace();
  const mountRef = useRef<HTMLDivElement | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const helperRef = useRef<THREE.SkeletonHelper | null>(null);
  const prefsRef = useRef(viewerPrefs);
  prefsRef.current = viewerPrefs;
  const showTargetSkeletonRef = useRef(state.showTargetSkeleton);
  showTargetSkeletonRef.current = state.showTargetSkeleton;
  const scrubbingRef = useRef(false);
  const pointerStartRef = useRef<{ x: number; y: number } | null>(null);
  const gizmoRef = useRef<TransformControls | null>(null);
  const gizmoDraggingRef = useRef(false);
  const framedSourceRef = useRef<string | null>(null);
  const [webglError, setWebglError] = useState<string | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [hasBones, setHasBones] = useState(false);
  const [gizmoMode, setGizmoMode] = useState<"translate" | "rotate" | "scale" | null>("translate");
  const [gizmoSpace, setGizmoSpace] = useState<"world" | "local">("world");
  const [gizmoSnap, setGizmoSnap] = useState(false);
  const [loadingStartedAt, setLoadingStartedAt] = useState<number | null>(null);

  useEffect(() => {
    setLoadingStartedAt(state.status === "loading" ? Date.now() : null);
  }, [state.status]);

  const frameBox = (box: THREE.Box3) => {
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!camera || !controls || box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z) || 1;
    const dist = (maxDim / (2 * Math.tan((camera.fov * Math.PI) / 360))) * 1.5 || 2;
    const direction = new THREE.Vector3(0.7, 0.55, 0.7).normalize();
    camera.position.copy(center).add(direction.multiplyScalar(dist));
    controls.target.copy(center);
    controls.update();
  };

  const expandByBones = (
    box: THREE.Box3,
    kind: "target" | "source",
    names: string[]
  ) => {
    for (const name of names) {
      const point = animationEngine.getBoneWorldPosition(kind, name);
      if (point) box.expandByPoint(point);
    }
  };

  const currentSceneBox = () => {
    const box = new THREE.Box3();
    if (animationEngine.previewRoot) box.expandByObject(animationEngine.previewRoot);
    expandByBones(box, "target", state.targetBones);
    const ghost = animationEngine.getSourceGhostRoot();
    if (state.showSourceGhost && ghost) {
      box.expandByObject(ghost);
      expandByBones(box, "source", state.sourceBones);
    }
    return box;
  };

  const frameTarget = () => {
    const box = new THREE.Box3();
    if (animationEngine.previewRoot) box.expandByObject(animationEngine.previewRoot);
    expandByBones(box, "target", state.targetBones);
    frameBox(box);
  };

  const frameSource = () => {
    const box = new THREE.Box3();
    const ghost = animationEngine.getSourceGhostRoot();
    if (ghost) box.expandByObject(ghost);
    expandByBones(box, "source", state.sourceBones);
    frameBox(box);
  };

  const frameBoth = () => {
    frameBox(currentSceneBox());
  };

  const focusSelectedBone = () => {
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!camera || !controls) return;
    const point =
      (state.selectedTargetBone
        ? animationEngine.getBoneWorldPosition("target", state.selectedTargetBone)
        : null) ||
      (state.selectedSourceBone
        ? animationEngine.getBoneWorldPosition("source", state.selectedSourceBone)
        : null);
    if (!point) return;
    const distance = camera.position.distanceTo(controls.target) || 2;
    const direction = camera.position.clone().sub(controls.target).normalize();
    controls.target.copy(point);
    camera.position.copy(point).add(direction.multiplyScalar(Math.max(0.4, distance * 0.55)));
    controls.update();
  };

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (error) {
      setWebglError(
        t("WebGL is unavailable in this browser{detail}. Export may still work.", {
          detail: error instanceof Error ? ` (${error.message})` : "",
        })
      );
      return;
    }
    const width = mount.clientWidth || 600;
    const height = mount.clientHeight || 400;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    mount.appendChild(renderer.domElement);

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.01, 2000);
    camera.position.set(2.2, 1.6, 2.2);
    cameraRef.current = camera;

    const pmrem = new THREE.PMREMGenerator(renderer);
    const environmentTarget = pmrem.fromScene(new RoomEnvironment(), 0.04);
    animationEngine.scene.environment = environmentTarget.texture;
    animationEngine.scene.environmentIntensity = 0.6;

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = prefsRef.current.auto_rotate;
    controlsRef.current = controls;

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

    let raf = 0;
    let last = performance.now();
    const loop = () => {
      raf = requestAnimationFrame(loop);
      const now = performance.now();
      const delta = Math.min((now - last) / 1000, 0.1);
      last = now;
      controls.update();
      if (!scrubbingRef.current) animationEngine.update(delta);
      renderer.render(animationEngine.scene, camera);
    };
    loop();

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      controls.dispose();
      animationEngine.scene.environment = null;
      environmentTarget.dispose();
      pmrem.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) {
        mount.removeChild(renderer.domElement);
      }
      cameraRef.current = null;
      controlsRef.current = null;
    };
  }, []);

  useEffect(() => {
    const root = animationEngine.previewRoot;
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!root || !camera || !controls) return;
    const box = new THREE.Box3().setFromObject(root);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z) || 1;
    const dist = (maxDim / (2 * Math.tan((camera.fov * Math.PI) / 360))) * 1.6 || 2;
    camera.position.set(center.x + dist * 0.7, center.y + dist * 0.55, center.z + dist * 0.7);
    controls.target.copy(center);
    controls.update();
  }, [state.previewVersion]);

  useEffect(() => {
    let raf = 0;
    let last = 0;
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      if (now - last < 66) return;
      last = now;
      if (!scrubbingRef.current) setTime(animationEngine.getCurrentTime());
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  useEffect(() => {
    setPlaying(animationEngine.playing);
  }, [state.version]);

  useEffect(() => {
    if (controlsRef.current) controlsRef.current.autoRotate = viewerPrefs.auto_rotate;
  }, [viewerPrefs.auto_rotate]);

  useEffect(() => {
    applyShadingMode(animationEngine.previewRoot, viewerPrefs.shading);
    applyShadingMode(animationEngine.getSourceGhostRoot(), viewerPrefs.shading);
  }, [viewerPrefs.shading, state.previewVersion]);

  useEffect(() => {
    applySceneLighting(animationEngine.scene, viewerPrefs.lighting);
    applySceneGrid(animationEngine.scene, viewerPrefs.grid);
  }, [viewerPrefs.lighting, viewerPrefs.grid]);

  useEffect(() => {
    const root = animationEngine.previewRoot;
    if (!root) {
      setHasBones(false);
      return;
    }
    const helper = new THREE.SkeletonHelper(root);
    if (helper.bones.length === 0) {
      helper.geometry.dispose();
      (helper.material as THREE.Material).dispose();
      setHasBones(false);
      return;
    }
    helper.visible = showTargetSkeletonRef.current;
    helper.renderOrder = 999;
    animationEngine.scene.add(helper);
    helperRef.current = helper;
    setHasBones(true);
    return () => {
      animationEngine.scene.remove(helper);
      helper.geometry.dispose();
      (helper.material as THREE.Material).dispose();
      if (helperRef.current === helper) helperRef.current = null;
    };
  }, [state.previewVersion]);

  useEffect(() => {
    if (helperRef.current) {
      helperRef.current.visible = state.showTargetSkeleton && hasBones;
    }
  }, [state.showTargetSkeleton, hasBones]);

  useEffect(() => {
    const root = animationEngine.getSourceGhostRoot();
    const camera = cameraRef.current;
    const mount = mountRef.current;
    const canvas = mount?.querySelector("canvas") ?? null;
    if (
      !root ||
      !camera ||
      !canvas ||
      !state.showSourceGhost ||
      !gizmoMode ||
      state.sourceBones.length === 0
    ) {
      return;
    }
    const control = new TransformControls(camera, canvas as HTMLCanvasElement);
    control.setMode(gizmoMode);
    control.setSpace(gizmoSpace);
    control.setTranslationSnap(gizmoSnap ? 0.1 : null);
    control.setRotationSnap(gizmoSnap ? THREE.MathUtils.degToRad(15) : null);
    control.setScaleSnap(gizmoSnap ? 0.1 : null);
    control.attach(root);
    const helper = control.getHelper();
    animationEngine.scene.add(helper);
    gizmoRef.current = control;
    const onDragging = (event: { value?: unknown }) => {
      const dragging = Boolean(event.value);
      gizmoDraggingRef.current = dragging;
      if (controlsRef.current) controlsRef.current.enabled = !dragging;
    };
    const onChange = () => {
      const sx = Math.max(0.001, Math.abs(root.scale.x) || 1);
      const sy = Math.max(0.001, Math.abs(root.scale.y) || 1);
      const sz = Math.max(0.001, Math.abs(root.scale.z) || 1);
      const scale = Math.max(0.001, Math.cbrt(sx * sy * sz));
      root.scale.setScalar(scale);
      const euler = root.rotation;
      animationEngine.setSourceAdjust(
        {
          scale,
          rotation: [
            THREE.MathUtils.radToDeg(euler.x),
            THREE.MathUtils.radToDeg(euler.y),
            THREE.MathUtils.radToDeg(euler.z),
          ],
          position: [root.position.x, root.position.y, root.position.z],
        },
        false
      );
    };
    control.addEventListener("dragging-changed", onDragging);
    control.addEventListener("objectChange", onChange);
    return () => {
      control.removeEventListener("dragging-changed", onDragging);
      control.removeEventListener("objectChange", onChange);
      control.detach();
      animationEngine.scene.remove(helper);
      control.dispose();
      if (gizmoRef.current === control) gizmoRef.current = null;
      gizmoDraggingRef.current = false;
      if (controlsRef.current) controlsRef.current.enabled = true;
    };
  }, [state.ghostVersion, state.showSourceGhost, state.sourceBones.length, gizmoMode, gizmoSpace, gizmoSnap]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      const key = event.key.toLowerCase();
      if (key === "g") setGizmoMode("translate");
      else if (key === "r") setGizmoMode("rotate");
      else if (key === "s") setGizmoMode("scale");
      else if (event.key === "Escape") setGizmoMode(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (!state.sourceUrl || framedSourceRef.current === state.sourceUrl) return;
    if (!animationEngine.previewRoot) return;
    framedSourceRef.current = state.sourceUrl;
    const frame = window.requestAnimationFrame(() => {
      frameBox(currentSceneBox());
    });
    return () => window.cancelAnimationFrame(frame);
  }, [state.sourceUrl, state.ghostVersion, state.previewVersion]);

  const pickBone = (clientX: number, clientY: number, preferSource: boolean) => {
    const mount = mountRef.current;
    const camera = cameraRef.current;
    if (!mount || !camera) return;
    const rect = mount.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const nearest = (kind: "target" | "source", names: string[]) => {
      let best: { name: string; distance: number } | null = null;
      for (const name of names) {
        const world = animationEngine.getBoneWorldPosition(kind, name);
        if (!world) continue;
        const projected = world.clone().project(camera);
        if (projected.z < -1 || projected.z > 1) continue;
        const x = rect.left + (projected.x * 0.5 + 0.5) * rect.width;
        const y = rect.top + (-projected.y * 0.5 + 0.5) * rect.height;
        const distance = Math.hypot(clientX - x, clientY - y);
        if (!best || distance < best.distance) best = { name, distance };
      }
      return best && best.distance <= 18 ? best : null;
    };
    const targetHit = nearest("target", state.targetBones);
    const sourceHit = state.showSourceGhost ? nearest("source", state.sourceBones) : null;
    const hit =
      preferSource && sourceHit
        ? { kind: "source" as const, name: sourceHit.name }
        : targetHit
          ? { kind: "target" as const, name: targetHit.name }
          : sourceHit
            ? { kind: "source" as const, name: sourceHit.name }
            : null;
    if (!hit) return;
    if (hit.kind === "source") {
      animationEngine.selectSourceBone(hit.name);
      return;
    }
    if (state.selectedSourceBone) {
      animationEngine.setMapping(state.selectedSourceBone, hit.name);
    } else {
      animationEngine.selectTargetBone(hit.name);
    }
  };

  const activeClip = state.clips.find((clip) => clip.key === state.activeClip);
  const selected = state.clips.filter((clip) => clip.selected).length;
  const duration = state.duration || 0;

  return (
    <div className="anim-workspace">
      <div
        ref={mountRef}
        className="anim-canvas"
        onPointerDown={(event) => {
          if (gizmoDraggingRef.current || gizmoRef.current?.dragging) return;
          pointerStartRef.current = { x: event.clientX, y: event.clientY };
        }}
        onPointerUp={(event) => {
          if (gizmoDraggingRef.current || gizmoRef.current?.dragging) {
            pointerStartRef.current = null;
            return;
          }
          const start = pointerStartRef.current;
          pointerStartRef.current = null;
          if (!start) return;
          if (Math.hypot(event.clientX - start.x, event.clientY - start.y) > 5) return;
          pickBone(event.clientX, event.clientY, event.shiftKey);
        }}
      />

      {state.targetBones.length === 0 && state.status !== "loading" && (
        <div className="anim-overlay">
          <span className="ve-icon">
            <PersonStanding size={26} />
          </span>
          <h2>{t("Animation studio")}</h2>
          <p>
            {t(
              "Upload a rigged model and a source animation. Map the bones on the left, preview here and export a combined GLB."
            )}
          </p>
        </div>
      )}

      {state.status === "loading" && (
        <div className="anim-loading-overlay">
          <AssetLoadingStage
            toolId="animation.create"
            label={t("Animation")}
            message={state.message || t("Loading…")}
            status="running"
            inputs={{ modelUrl: state.targetUrl || undefined }}
            started={loadingStartedAt}
          />
        </div>
      )}

      {webglError && (
        <div className="anim-overlay">
          <p className="anim-error">{webglError}</p>
        </div>
      )}

      {state.targetBones.length > 0 && state.status !== "loading" && !webglError && (
        <div className="viewer-corner-cluster">
          <OrientationGizmo
            getCamera={() => cameraRef.current}
            onSnap={(axis: ViewAxis) =>
              animateCameraSnap(cameraRef.current, controlsRef.current, axis)
            }
            onOrbit={(dx, dy) => orbitCameraBy(controlsRef.current, dx, dy)}
            onZoom={(delta) => zoomCameraBy(cameraRef.current, controlsRef.current, delta)}
            onReset={frameBoth}
          />
          <ViewerControlRail>
            <RailButton title={t("Frame target model")} onClick={frameTarget}>
              <Scan />
            </RailButton>
            <RailButton
              title={t("Frame source skeleton")}
              disabled={!state.showSourceGhost || state.sourceBones.length === 0}
              onClick={frameSource}
            >
              <RailGlyph>{t("Src")}</RailGlyph>
            </RailButton>
            <RailButton title={t("Frame target and source")} onClick={frameBoth}>
              <RailGlyph>{t("Both")}</RailGlyph>
            </RailButton>
            <RailButton
              title={t("Focus the selected bone")}
              disabled={!state.selectedSourceBone && !state.selectedTargetBone}
              onClick={focusSelectedBone}
            >
              <RailGlyph>{t("Focus")}</RailGlyph>
            </RailButton>
            <RailDivider />
            <RailButton
              title={t("Auto rotate")}
              active={viewerPrefs.auto_rotate}
              onClick={() => setViewerPref("auto_rotate", !viewerPrefs.auto_rotate)}
            >
              <RotateCw size={14} />
            </RailButton>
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
            <RailButton
              title={t("Grid")}
              active={viewerPrefs.grid}
              onClick={() => setViewerPref("grid", !viewerPrefs.grid)}
            >
              <Grid3x3 />
            </RailButton>
            {hasBones && (
              <RailButton
                title={
                  state.showTargetSkeleton
                    ? t("Hide target skeleton")
                    : t("Show target skeleton")
                }
                active={state.showTargetSkeleton}
                onClick={() => animationEngine.setShowTargetSkeleton(!state.showTargetSkeleton)}
              >
                <Bone size={14} />
              </RailButton>
            )}
            <RailButton
              title={t("Lighting: {mode}", {
                mode: {
                  studio: t("Studio"),
                  neutral: t("Neutral"),
                  contrast: t("Contrast"),
                }[viewerPrefs.lighting],
              })}
              onClick={() => {
                const order = ["studio", "neutral", "contrast"] as const;
                const next = order[(order.indexOf(viewerPrefs.lighting) + 1) % order.length];
                setViewerPref("lighting", next);
              }}
            >
              <Sun />
            </RailButton>
            <RailButton
              title={playing ? t("Pause") : t("Play")}
              active={playing}
              disabled={!activeClip}
              onClick={() => {
                animationEngine.togglePlay();
                setPlaying(animationEngine.playing);
              }}
            >
              {playing ? <Pause size={14} /> : <Play size={14} />}
            </RailButton>
            {state.sourceBones.length > 0 && state.showSourceGhost && (
              <>
                <RailDivider />
                <RailButton
                  title={t("Move source (G)")}
                  active={gizmoMode === "translate"}
                  onClick={() => setGizmoMode(gizmoMode === "translate" ? null : "translate")}
                >
                  <RailGlyph>Mv</RailGlyph>
                </RailButton>
                <RailButton
                  title={t("Rotate source (R)")}
                  active={gizmoMode === "rotate"}
                  onClick={() => setGizmoMode(gizmoMode === "rotate" ? null : "rotate")}
                >
                  <RailGlyph>Rt</RailGlyph>
                </RailButton>
                <RailButton
                  title={t("Scale source (S)")}
                  active={gizmoMode === "scale"}
                  onClick={() => setGizmoMode(gizmoMode === "scale" ? null : "scale")}
                >
                  <RailGlyph>Sc</RailGlyph>
                </RailButton>
                <RailButton
                  title={t("Toggle gizmo space (world/local)")}
                  active={gizmoSpace === "local"}
                  onClick={() => setGizmoSpace(gizmoSpace === "world" ? "local" : "world")}
                >
                  <RailGlyph>{gizmoSpace === "world" ? "W" : "L"}</RailGlyph>
                </RailButton>
                <RailButton
                  title={t("Gizmo snap (0.1 / 15° / 10%)")}
                  active={gizmoSnap}
                  onClick={() => setGizmoSnap((value) => !value)}
                >
                  <RailGlyph>Sn</RailGlyph>
                </RailButton>
              </>
            )}
          </ViewerControlRail>
        </div>
      )}

      {state.targetBones.length > 0 && state.status !== "loading" && (
        <div className="anim-timeline">
          <button
            type="button"
            className="icon-btn anim-play"
            title={playing ? t("Pause") : t("Play")}
            onClick={() => {
              animationEngine.togglePlay();
              setPlaying(animationEngine.playing);
            }}
            disabled={!activeClip}
          >
            {playing ? <Pause size={16} /> : <Play size={16} />}
          </button>
          <input
            type="range"
            min={0}
            max={duration || 1}
            step={0.01}
            value={Math.min(time, duration || 1)}
            disabled={!activeClip}
            onPointerDown={() => {
              scrubbingRef.current = true;
            }}
            onPointerUp={() => {
              scrubbingRef.current = false;
            }}
            onChange={(event) => {
              const next = Number(event.target.value);
              setTime(next);
              animationEngine.setTime(next);
            }}
          />
          <span className="anim-time">
            {time.toFixed(2)} / {duration.toFixed(2)}s
          </span>
          <span className="anim-active">
            {activeClip ? activeClip.name : t("no active clip")}
            {selected > 1 ? ` · ${t("{count} in export", { count: selected })}` : ""}
          </span>
        </div>
      )}
    </div>
  );
}
