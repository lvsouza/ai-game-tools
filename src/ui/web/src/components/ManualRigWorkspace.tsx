import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { TransformControls } from "three/examples/jsm/controls/TransformControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { manualRigEngine } from "../rig/rigEngine";
import { useManualRigState } from "../rig/useManualRig";
import { useWorkspace } from "../state/store";
import { Box, Grid3x3, Pause, RotateCw, Scan, Sun } from "lucide-react";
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

export function ManualRigWorkspace() {
  const state = useManualRigState();
  const { getFile, viewerPrefs, setViewerPref, t } = useWorkspace();
  const modelInputUrl = getFile("rig.manual", "model")?.blobUrl;
  const mountRef = useRef<HTMLDivElement | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const transformRef = useRef<TransformControls | null>(null);
  const stateRef = useRef(state);
  stateRef.current = state;
  const [webglError, setWebglError] = useState<string | null>(null);
  const [loadingStartedAt, setLoadingStartedAt] = useState<number | null>(null);

  useEffect(() => {
    setLoadingStartedAt(state.status === "loading" ? Date.now() : null);
  }, [state.status]);

  const frameScene = () => {
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!camera || !controls) return;
    const box = new THREE.Box3();
    box.expandByObject(manualRigEngine.modelGroup.visible ? manualRigEngine.modelGroup : manualRigEngine.skinnedGroup);
    if (stateRef.current.skeletonLoaded) box.expandByObject(manualRigEngine.skeletonGroup);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z) || 1;
    const dist = (maxDim / (2 * Math.tan((camera.fov * Math.PI) / 360))) * 1.8 || 2;
    const dir = new THREE.Vector3(0.7, 0.55, 0.7).normalize();
    camera.position.copy(center).add(dir.multiplyScalar(dist));
    controls.target.copy(center);
    controls.update();
  };

  useEffect(() => {
    void manualRigEngine.init();
  }, []);

  useEffect(() => {
    if (controlsRef.current) controlsRef.current.autoRotate = viewerPrefs.auto_rotate;
  }, [viewerPrefs.auto_rotate]);

  useEffect(() => {
    applySceneLighting(manualRigEngine.scene, viewerPrefs.lighting);
    applySceneGrid(manualRigEngine.scene, viewerPrefs.grid);
    applyShadingMode(manualRigEngine.modelGroup, viewerPrefs.shading);
    applyShadingMode(manualRigEngine.skinnedGroup, viewerPrefs.shading);
  }, [viewerPrefs.lighting, viewerPrefs.grid, viewerPrefs.shading, state.modelLoaded, state.skinReady]);

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (error) {
      setWebglError(
        t("WebGL unavailable: {error}", {
          error: error instanceof Error ? error.message : "",
        })
      );
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(mount.clientWidth || 600, mount.clientHeight || 400);
    mount.appendChild(renderer.domElement);
    const camera = new THREE.PerspectiveCamera(45, (mount.clientWidth || 600) / (mount.clientHeight || 400), 0.01, 5000);
    camera.position.set(2.2, 1.6, 2.2);
    cameraRef.current = camera;
    const pmrem = new THREE.PMREMGenerator(renderer);
    const env = pmrem.fromScene(new RoomEnvironment(), 0.04);
    manualRigEngine.scene.environment = env.texture;
    manualRigEngine.scene.environmentIntensity = 0.55;
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = viewerPrefs.auto_rotate;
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

    const raycaster = new THREE.Raycaster();
    let dragBoneName: string | null = null;
    let painting = false;
    let pointerDown: { x: number; y: number; hitBone: boolean } | null = null;
    const normalized = (event: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      return new THREE.Vector2(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        -((event.clientY - rect.top) / rect.height) * 2 + 1
      );
    };
    const pickBone = (event: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      let best: { name: string; distance: number } | null = null;
      for (const entry of manualRigEngine.getBonesForPicking()) {
        const p = entry.world.clone().project(camera);
        if (p.z < -1 || p.z > 1) continue;
        const x = rect.left + (p.x * 0.5 + 0.5) * rect.width;
        const y = rect.top + (-p.y * 0.5 + 0.5) * rect.height;
        const distance = Math.hypot(event.clientX - x, event.clientY - y);
        if (!best || distance < best.distance) best = { name: entry.name, distance };
      }
      return best && best.distance <= 18 ? best.name : null;
    };
    const raycastSkinned = (event: PointerEvent) => {
      raycaster.setFromCamera(normalized(event), camera);
      const hits = raycaster.intersectObjects(manualRigEngine.skinnedMeshes, true);
      return hits.find((hit) => (hit.object as THREE.Mesh).isMesh) ?? null;
    };
    const dragTarget = (event: PointerEvent, boneName: string) => {
      raycaster.setFromCamera(normalized(event), camera);
      const hits = raycaster.intersectObjects(manualRigEngine.modelMeshes, true);
      if (hits.length > 0) {
        const first = hits[0].point.clone();
        const box = new THREE.Box3().setFromObject(manualRigEngine.modelGroup);
        const size = box.getSize(new THREE.Vector3());
        const offset = Math.max(1, size.length() * 2);
        const reverse = new THREE.Raycaster(
          first.clone().add(raycaster.ray.direction.clone().multiplyScalar(offset)),
          raycaster.ray.direction.clone().negate()
        );
        const back = reverse.intersectObjects(manualRigEngine.modelMeshes, true);
        const last = back[0]?.point.clone() ?? first;
        return first.add(last).multiplyScalar(0.5);
      }
      const bonePoint = manualRigEngine.getBoneWorldPosition(boneName);
      if (!bonePoint) return null;
      const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(
        camera.getWorldDirection(new THREE.Vector3()).normalize(),
        bonePoint
      );
      return raycaster.ray.intersectPlane(plane, new THREE.Vector3());
    };

    const onPointerDown = (event: PointerEvent) => {
      if (event.button !== 0) return;
      const current = stateRef.current;
      pointerDown = null;
      if (current.step === "joints" && current.editMode === "drag") {
        const bone = pickBone(event);
        pointerDown = { x: event.clientX, y: event.clientY, hitBone: Boolean(bone) };
        if (!bone) return;
        event.preventDefault();
        event.stopPropagation();
        controls.enabled = false;
        dragBoneName = bone;
        manualRigEngine.selectBone(bone);
        manualRigEngine.beginBoneDrag(bone);
        const point = dragTarget(event, bone);
        if (point) manualRigEngine.moveBoneToWorld(bone, point);
        return;
      }
      if (current.step === "joints" && current.editMode === "gizmo") {
        if (transformRef.current?.axis) return;
        const bone = pickBone(event);
        pointerDown = { x: event.clientX, y: event.clientY, hitBone: Boolean(bone) };
        if (bone) {
          event.stopPropagation();
          manualRigEngine.selectBone(bone);
        }
        return;
      }
      if (current.step === "weights" && current.weightPaintEnabled) {
        const hit = raycastSkinned(event);
        if (!hit) return;
        event.preventDefault();
        event.stopPropagation();
        controls.enabled = false;
        painting = true;
        manualRigEngine.beginWeightStroke();
        manualRigEngine.paintAt(hit, camera);
        manualRigEngine.updateBrushCursor(hit.point, camera);
        return;
      }
      const bone = pickBone(event);
      if (bone && current.step === "joints") manualRigEngine.selectBone(bone);
    };
    const onPointerMove = (event: PointerEvent) => {
      const current = stateRef.current;
      if (dragBoneName) {
        const point = dragTarget(event, dragBoneName);
        if (point) manualRigEngine.moveBoneToWorld(dragBoneName, point);
        return;
      }
      if (painting) {
        const hit = raycastSkinned(event);
        if (hit) {
          manualRigEngine.paintAt(hit, camera);
          manualRigEngine.updateBrushCursor(hit.point, camera);
        } else {
          manualRigEngine.updateBrushCursor(null, camera);
        }
        return;
      }
      if (current.step === "weights" && current.weightPaintEnabled) {
        const hit = raycastSkinned(event);
        manualRigEngine.updateBrushCursor(hit?.point ?? null, camera);
      }
    };
    const finishPointer = (event: PointerEvent) => {
      if (dragBoneName) {
        manualRigEngine.endBoneDrag();
        dragBoneName = null;
        controls.enabled = true;
      }
      if (painting) {
        painting = false;
        manualRigEngine.endWeightStroke();
        controls.enabled = true;
      }
      const down = pointerDown;
      pointerDown = null;
      if (!down || down.hitBone || transformRef.current?.dragging) return;
      const moved = Math.hypot(event.clientX - down.x, event.clientY - down.y);
      if (moved <= 4) manualRigEngine.selectBone(null);
    };

    renderer.domElement.addEventListener("pointerdown", onPointerDown, true);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", finishPointer);

    let raf = 0;
    let last = performance.now();
    const loop = () => {
      raf = requestAnimationFrame(loop);
      const now = performance.now();
      const delta = Math.min((now - last) / 1000, 0.1);
      last = now;
      controls.update();
      manualRigEngine.update(delta);
      renderer.render(manualRigEngine.scene, camera);
    };
    loop();
    resize();
    return () => {
      cancelAnimationFrame(raf);
      renderer.domElement.removeEventListener("pointerdown", onPointerDown, true);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", finishPointer);
      observer.disconnect();
      controls.dispose();
      manualRigEngine.scene.environment = null;
      env.dispose();
      pmrem.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) mount.removeChild(renderer.domElement);
      cameraRef.current = null;
      controlsRef.current = null;
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))
      ) {
        return;
      }
      if (!(event.ctrlKey || event.metaKey)) return;
      const key = event.key.toLowerCase();
      if (key !== "z" && key !== "y") return;
      event.preventDefault();
      const redo = key === "y" || event.shiftKey;
      manualRigEngine.stopPreview();
      const current = manualRigEngine.getState();
      const weightAvailable =
        current.step === "weights" &&
        (redo ? current.weightRedoCount : current.weightUndoCount) > 0;
      if (weightAvailable) {
        if (redo) manualRigEngine.redoWeightStroke();
        else manualRigEngine.undoWeightStroke();
        return;
      }
      if (redo) manualRigEngine.redo();
      else manualRigEngine.undo();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => frameScene(), 30);
    return () => window.clearTimeout(timer);
  }, [state.frameVersion]);

  useEffect(() => {
    const boneName = state.selectedBone;
    const camera = cameraRef.current;
    const mount = mountRef.current;
    const canvas = mount?.querySelector("canvas") ?? null;
    if (
      state.step !== "joints" ||
      state.editMode !== "gizmo" ||
      !boneName ||
      !camera ||
      !canvas ||
      !state.skeletonLoaded
    ) {
      return;
    }
    const bone = manualRigEngine.findBone(boneName);
    if (!bone) return;
    const control = new TransformControls(camera, canvas as HTMLCanvasElement);
    control.setMode("translate");
    control.attach(bone);
    const helper = control.getHelper();
    manualRigEngine.scene.add(helper);
    transformRef.current = control;
    const onDragging = (event: { value?: unknown }) => {
      const dragging = Boolean(event.value);
      if (controlsRef.current) controlsRef.current.enabled = !dragging;
      if (dragging) manualRigEngine.beginBoneDrag(boneName);
      else manualRigEngine.endBoneDrag();
    };
    const onChange = () => manualRigEngine.onBoneTransformed();
    control.addEventListener("dragging-changed", onDragging);
    control.addEventListener("objectChange", onChange);
    return () => {
      control.removeEventListener("dragging-changed", onDragging);
      control.removeEventListener("objectChange", onChange);
      control.detach();
      manualRigEngine.scene.remove(helper);
      control.dispose();
      if (transformRef.current === control) transformRef.current = null;
      if (controlsRef.current) controlsRef.current.enabled = true;
    };
  }, [state.selectedBone, state.editMode, state.step, state.skeletonLoaded, state.presetId]);

  useEffect(() => {
    if (state.step !== "model" || state.editMode !== "model") return;
    const camera = cameraRef.current;
    const mount = mountRef.current;
    const canvas = mount?.querySelector("canvas") ?? null;
    if (!camera || !canvas || !state.modelLoaded) return;
    const control = new TransformControls(camera, canvas as HTMLCanvasElement);
    control.setMode("translate");
    control.attach(manualRigEngine.modelGroup);
    const helper = control.getHelper();
    manualRigEngine.scene.add(helper);
    const onDragging = (event: { value?: unknown }) => {
      const dragging = Boolean(event.value);
      if (controlsRef.current) controlsRef.current.enabled = !dragging;
      if (dragging) manualRigEngine.pushUndo();
    };
    const onChange = () => manualRigEngine.refreshAfterModelTransform();
    control.addEventListener("dragging-changed", onDragging);
    control.addEventListener("objectChange", onChange);
    return () => {
      control.removeEventListener("dragging-changed", onDragging);
      control.removeEventListener("objectChange", onChange);
      control.detach();
      manualRigEngine.scene.remove(helper);
      control.dispose();
      if (controlsRef.current) controlsRef.current.enabled = true;
    };
  }, [state.step, state.editMode, state.modelLoaded]);

  if (webglError) {
    return <div className="viewport-error"><div className="error-banner"><span>{webglError}</span></div></div>;
  }

  return (
    <div className="anim-workspace">
      <div ref={mountRef} className="anim-canvas" />
      <div className="viewer-corner-cluster">
        <OrientationGizmo
          getCamera={() => cameraRef.current}
          onSnap={(axis: ViewAxis) =>
            animateCameraSnap(cameraRef.current, controlsRef.current, axis)
          }
          onOrbit={(dx, dy) => orbitCameraBy(controlsRef.current, dx, dy)}
          onZoom={(delta) => zoomCameraBy(cameraRef.current, controlsRef.current, delta)}
          onReset={frameScene}
        />
        <ViewerControlRail>
          <RailButton title={t("Frame scene")} onClick={frameScene}>
            <Scan />
          </RailButton>
          <RailButton
            title={t("Auto rotate")}
            active={viewerPrefs.auto_rotate}
            onClick={() => setViewerPref("auto_rotate", !viewerPrefs.auto_rotate)}
          >
            <RotateCw size={14} />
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
          <RailButton
            title={t("Grid")}
            active={viewerPrefs.grid}
            onClick={() => setViewerPref("grid", !viewerPrefs.grid)}
          >
            <Grid3x3 />
          </RailButton>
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
          {state.step === "joints" && state.skeletonLoaded && state.modelLoaded && (
            <>
              <RailDivider />
              <RailButton
                title={t("Drag on the mesh")}
                active={state.editMode === "drag"}
                onClick={() => manualRigEngine.setEditMode("drag")}
              >
                <RailGlyph>Dr</RailGlyph>
              </RailButton>
              <RailButton
                title={t("Transform gizmo")}
                active={state.editMode === "gizmo"}
                onClick={() => manualRigEngine.setEditMode("gizmo")}
              >
                <RailGlyph>Gz</RailGlyph>
              </RailButton>
              <RailButton
                title={t("Move model")}
                active={state.editMode === "model"}
                onClick={() => manualRigEngine.setEditMode("model")}
              >
                <RailGlyph>Md</RailGlyph>
              </RailButton>
            </>
          )}
        </ViewerControlRail>
      </div>
      {state.status === "loading" && (
        <div className="anim-loading-overlay">
          <AssetLoadingStage
            toolId="rig.manual"
            label={t("Manual rig")}
            message={state.message || t("Loading…")}
            status="running"
            inputs={{ modelUrl: modelInputUrl }}
            started={loadingStartedAt}
          />
        </div>
      )}
      {state.modelLoaded && !state.skeletonLoaded && (
        <div className="anim-overlay"><p>{t("Choose a skeleton preset on the left.")}</p></div>
      )}
      {state.previewClipId && (
        <div className="anim-timeline">
          <button
            type="button"
            className="icon-btn anim-play"
            title={t("Stop preview")}
            onClick={() => manualRigEngine.stopPreview()}
          >
            <Pause size={16} />
          </button>
          <span className="anim-active">{t("Previewing clip")}</span>
        </div>
      )}
    </div>
  );
}
