import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { useWorkspace } from "../state/store";
import { IconRotate, IconBone, IconCube } from "./icons";

/**
 * Malhas de shape exportadas só com POSITION chegam sem normais e sem
 * material. Sem isso o material default do glTF (metalness=1) renderiza
 * preto/vazado no three.js — enquanto no Blender aparece normal.
 */
function prepareMesh(object: THREE.Object3D) {
  const mesh = object as THREE.Mesh;
  if (!mesh.isMesh || !mesh.geometry) return;

  if (!mesh.geometry.attributes.normal) {
    mesh.geometry.computeVertexNormals();
  }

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

export interface Model3DViewerProps {
  url: string;
  name: string;
}

/** three.js GLB viewer: orbit/zoom, grid, auto-rotate and skeleton overlay. */
export function Model3DViewer({ url, name }: Model3DViewerProps) {
  const { viewerPrefs, setViewerPref } = useWorkspace();
  const mountRef = useRef<HTMLDivElement | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const rootRef = useRef<THREE.Object3D | null>(null);
  const helpersRef = useRef<THREE.SkeletonHelper[]>([]);
  const prefsRef = useRef(viewerPrefs);
  prefsRef.current = viewerPrefs;

  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [errorText, setErrorText] = useState("");
  const [triangles, setTriangles] = useState<number | null>(null);
  const [hasSkin, setHasSkin] = useState(false);

  useEffect(() => {
    if (controlsRef.current) controlsRef.current.autoRotate = viewerPrefs.auto_rotate;
  }, [viewerPrefs.auto_rotate]);

  useEffect(() => {
    applyWireframe(rootRef.current, viewerPrefs.wireframe);
  }, [viewerPrefs.wireframe]);

  useEffect(() => {
    helpersRef.current.forEach((helper) => {
      helper.visible = viewerPrefs.skeleton && hasSkin;
    });
  }, [viewerPrefs.skeleton, hasSkin]);

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;

    setStatus("loading");
    setHasSkin(false);
    setTriangles(null);

    const width = mount.clientWidth || 600;
    const height = mount.clientHeight || 400;

    const scene = new THREE.Scene();

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.01, 2000);
    camera.position.set(2.2, 1.6, 2.2);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (error) {
      // Sem WebGL (driver ausente, VM, bloqueio do navegador): mostra o erro
      // e mantém o download acessível em vez de derrubar a aplicação.
      setStatus("error");
      setErrorText(
        `WebGL indisponível neste navegador${
          error instanceof Error ? ` (${error.message})` : ""
        }. Baixe o arquivo para inspecionar em outro visualizador.`
      );
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    mount.appendChild(renderer.domElement);

    // Ambiente neutro: evita que materiais metálicos/default (metalness=1)
    // fiquem pretos por falta de reflexos, como ocorria com os shapes crus.
    const pmrem = new THREE.PMREMGenerator(renderer);
    const environmentTarget = pmrem.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = environmentTarget.texture;
    scene.environmentIntensity = 0.6;

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = prefsRef.current.auto_rotate;
    controls.autoRotateSpeed = 1.6;
    controlsRef.current = controls;

    scene.add(new THREE.AmbientLight(0xffffff, 0.55));
    const key = new THREE.DirectionalLight(0xffffff, 2.1);
    key.position.set(3, 5, 2);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0x7c6cff, 0.8);
    rim.position.set(-4, 2, -3);
    scene.add(rim);

    const grid = new THREE.GridHelper(10, 20, 0x2a3142, 0x171d2a);
    grid.position.y = -0.001;
    scene.add(grid);

    let disposed = false;

    const loader = new GLTFLoader();
    loader.load(
      url,
      (gltf) => {
        if (disposed) return;
        const root = gltf.scene;
        rootRef.current = root;
        root.traverse(prepareMesh);
        scene.add(root);
        applyWireframe(root, prefsRef.current.wireframe);

        // Skeleton helpers (kept invisible until toggled). Os ossos de um GLB
        // rigado ficam sob a armature, como irmãos da malha — por isso o helper
        // é criado a partir do root (não do SkinnedMesh), que não os enxergaria.
        // Também cobre shapes com ossos anexados, mesmo sem skin.
        const helpers: THREE.SkeletonHelper[] = [];
        const helper = new THREE.SkeletonHelper(root);
        if (helper.bones.length > 0) {
          helper.visible = prefsRef.current.skeleton;
          helper.renderOrder = 999;
          (helper.material as THREE.LineBasicMaterial).linewidth = 2;
          helpers.push(helper);
          scene.add(helper);
        } else {
          helper.geometry.dispose();
          (helper.material as THREE.Material).dispose();
        }
        helpersRef.current = helpers;
        setHasSkin(helpers.length > 0);

        // Frame the model.
        const box = new THREE.Box3().setFromObject(root);
        const size = box.getSize(new THREE.Vector3());
        const center = box.getCenter(new THREE.Vector3());
        const maxDim = Math.max(size.x, size.y, size.z) || 1;
        const dist = ((maxDim / (2 * Math.tan((camera.fov * Math.PI) / 360))) * 1.6) || 2;
        camera.position.set(center.x + dist * 0.7, center.y + dist * 0.55, center.z + dist * 0.7);
        controls.target.copy(center);

        let tri = 0;
        root.traverse((object) => {
          const geometry = (object as THREE.Mesh).geometry as THREE.BufferGeometry | undefined;
          if (geometry) {
            const position = geometry.attributes.position;
            const count = geometry.index
              ? geometry.index.count / 3
              : position
                ? position.count / 3
                : 0;
            tri += count;
          }
        });
        setTriangles(Math.round(tri));
        setStatus("ready");
      },
      undefined,
      (error) => {
        if (disposed) return;
        console.error("3D viewer:", error);
        setErrorText(
          "Não foi possível carregar o modelo no visualizador. O download continua disponível."
        );
        setStatus("error");
      }
    );

    const resize = () => {
      const w = mount.clientWidth;
      const h = mount.clientHeight;
      if (w === 0 || h === 0) return;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(mount);

    let raf = 0;
    const animate = () => {
      raf = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      observer.disconnect();
      controls.dispose();
      environmentTarget.dispose();
      pmrem.dispose();
      renderer.dispose();
      rootRef.current?.traverse((object) => {
        const mesh = object as THREE.Mesh;
        if (mesh.geometry) mesh.geometry.dispose();
        const material = mesh.material as THREE.Material | THREE.Material[] | undefined;
        if (Array.isArray(material)) material.forEach((m) => m.dispose());
        else material?.dispose();
      });
      helpersRef.current.forEach((helper) => {
        helper.geometry.dispose();
        (helper.material as THREE.Material).dispose();
        helper.removeFromParent();
      });
      rootRef.current = null;
      helpersRef.current = [];
      controlsRef.current = null;
      if (renderer.domElement.parentElement === mount) {
        mount.removeChild(renderer.domElement);
      }
    };
  }, [url]);

  return (
    <div className="viewer3d">
      <div ref={mountRef} style={{ width: "100%", height: "100%" }} />
      {status === "loading" && (
        <div className="empty-state" style={{ position: "absolute", inset: 0 }}>
          <span className="spinner large" style={{ color: "var(--accent-2)" }} />
          <span>Carregando modelo…</span>
        </div>
      )}
      {status === "error" && (
        <div className="empty-state" style={{ position: "absolute", inset: 0 }}>
          <IconCube size={30} />
          <span style={{ maxWidth: 320 }}>{errorText}</span>
        </div>
      )}
      {status === "ready" && (
        <>
          <div className="viewer3d-toolbar">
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
            {hasSkin && (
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
          <div className="viewer-status">
            <span>{name}</span>
            {triangles !== null && (
              <>
                <span style={{ opacity: 0.5 }}>·</span>
                <span>{triangles.toLocaleString("pt-BR")} faces</span>
              </>
            )}
            {hasSkin && viewerPrefs.skeleton && (
              <>
                <span style={{ opacity: 0.5 }}>·</span>
                <span>esqueleto visível</span>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}
