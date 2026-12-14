import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { animationEngine } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { useWorkspace } from "../state/store";
import { IconAnimation, IconBone, IconCube, IconPause, IconPlay, IconRotate } from "./icons";

function applyWireframe(root: THREE.Object3D | null, enabled: boolean) {
  root?.traverse((object) => {
    const mesh = object as THREE.Mesh;
    const material = mesh.material as
      | (THREE.Material & { wireframe?: boolean })
      | (THREE.Material & { wireframe?: boolean })[]
      | undefined;
    if (Array.isArray(material)) {
      material.forEach((m) => {
        if (m.wireframe !== undefined) m.wireframe = enabled;
      });
    } else if (material?.wireframe !== undefined) {
      material.wireframe = enabled;
    }
  });
}

/**
 * Viewport da ferramenta Animação: renderiza a cena do motor (clone do rig +
 * mixer) com timeline para pré-visualizar e alternar os clipes.
 */
export function AnimationWorkspace() {
  const state = useAnimationState();
  const { viewerPrefs, setViewerPref } = useWorkspace();
  const mountRef = useRef<HTMLDivElement | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const helperRef = useRef<THREE.SkeletonHelper | null>(null);
  const prefsRef = useRef(viewerPrefs);
  prefsRef.current = viewerPrefs;
  const scrubbingRef = useRef(false);
  const [webglError, setWebglError] = useState<string | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [hasBones, setHasBones] = useState(false);

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (error) {
      setWebglError(
        `WebGL indisponível neste navegador${
          error instanceof Error ? ` (${error.message})` : ""
        }. A exportação ainda pode funcionar.`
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
    applyWireframe(animationEngine.previewRoot, viewerPrefs.wireframe);
  }, [viewerPrefs.wireframe, state.previewVersion]);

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
    helper.visible = prefsRef.current.skeleton;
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
    if (helperRef.current) helperRef.current.visible = viewerPrefs.skeleton && hasBones;
  }, [viewerPrefs.skeleton, hasBones]);

  const activeClip = state.clips.find((clip) => clip.key === state.activeClip);
  const selected = state.clips.filter((clip) => clip.selected).length;
  const duration = state.duration || 0;

  return (
    <div className="anim-workspace">
      <div ref={mountRef} className="anim-canvas" />

      {state.targetBones.length === 0 && state.status !== "loading" && (
        <div className="anim-overlay">
          <span className="ve-icon">
            <IconAnimation size={26} />
          </span>
          <h2>Estúdio de animação</h2>
          <p>
            Envie um modelo rigado e uma animação de origem. Correlacione os ossos à
            esquerda, pré-visualize aqui e exporte um GLB combinado.
          </p>
        </div>
      )}

      {state.status === "loading" && (
        <div className="anim-overlay">
          <span className="spinner large" />
          <p>{state.message || "Carregando…"}</p>
        </div>
      )}

      {webglError && (
        <div className="anim-overlay">
          <p className="anim-error">{webglError}</p>
        </div>
      )}

      {state.targetBones.length > 0 && state.status !== "loading" && !webglError && (
        <div className="viewer3d-toolbar" style={{ zIndex: 5 }}>
          <button
            type="button"
            className={`icon-btn${viewerPrefs.auto_rotate ? " active" : ""}`}
            title="Rotação automática"
            onClick={() => setViewerPref("auto_rotate", !viewerPrefs.auto_rotate)}
          >
            <IconRotate size={15} />
          </button>
          <button
            type="button"
            className={`icon-btn${viewerPrefs.wireframe ? " active" : ""}`}
            title="Malha (wireframe)"
            onClick={() => setViewerPref("wireframe", !viewerPrefs.wireframe)}
          >
            <IconCube size={15} />
          </button>
          {hasBones && (
            <button
              type="button"
              className={`icon-btn${viewerPrefs.skeleton ? " active" : ""}`}
              title="Mostrar esqueleto"
              onClick={() => setViewerPref("skeleton", !viewerPrefs.skeleton)}
            >
              <IconBone size={15} />
            </button>
          )}
        </div>
      )}

      {state.targetBones.length > 0 && state.status !== "loading" && (
        <div className="anim-timeline">
          <button
            type="button"
            className="icon-btn anim-play"
            title={playing ? "Pausar" : "Reproduzir"}
            onClick={() => {
              animationEngine.togglePlay();
              setPlaying(animationEngine.playing);
            }}
            disabled={!activeClip}
          >
            {playing ? <IconPause size={16} /> : <IconPlay size={16} />}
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
            {activeClip ? activeClip.name : "sem clipe ativo"}
            {selected > 1 ? ` · ${selected} no export` : ""}
          </span>
        </div>
      )}
    </div>
  );
}
