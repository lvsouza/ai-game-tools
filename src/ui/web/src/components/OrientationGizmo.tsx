import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { useWorkspace } from "../state/store";
import type { ViewAxis } from "./canvas/viewerNavigation";

const SIZE = 116;
const CENTER = SIZE / 2;
const RADIUS = 37;

const AXES: { axis: ViewAxis; label: string; colorClass: string }[] = [
  { axis: "+x", label: "X", colorClass: "x" },
  { axis: "-x", label: "-X", colorClass: "x" },
  { axis: "+y", label: "Y", colorClass: "y" },
  { axis: "-y", label: "-Y", colorClass: "y" },
  { axis: "+z", label: "Z", colorClass: "z" },
  { axis: "-z", label: "-Z", colorClass: "z" },
];

const AXIS_VECTORS: Record<ViewAxis, THREE.Vector3> = {
  "+x": new THREE.Vector3(1, 0, 0),
  "-x": new THREE.Vector3(-1, 0, 0),
  "+y": new THREE.Vector3(0, 1, 0),
  "-y": new THREE.Vector3(0, -1, 0),
  "+z": new THREE.Vector3(0, 0, 1),
  "-z": new THREE.Vector3(0, 0, -1),
};

const INITIAL_POSITIONS = Object.fromEntries(
  AXES.map(({ axis }) => [axis, { x: 0, y: 0, z: 0 }])
) as Record<ViewAxis, { x: number; y: number; z: number }>;

interface OrientationGizmoProps {
  getCamera: () => THREE.Camera | null;
  onSnap: (axis: ViewAxis) => void;
  onOrbit: (dx: number, dy: number) => void;
  onZoom?: (delta: number) => void;
  onReset?: () => void;
}

export function OrientationGizmo({
  getCamera,
  onSnap,
  onOrbit,
  onZoom,
  onReset,
}: OrientationGizmoProps) {
  const { t } = useWorkspace();
  const [positions, setPositions] =
    useState<Record<ViewAxis, { x: number; y: number; z: number }>>(INITIAL_POSITIONS);
  const lastKeyRef = useRef("");
  const lastPositionsRef = useRef(positions);
  lastPositionsRef.current = positions;
  const dragRef = useRef<{ x: number; y: number; pointerId: number } | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const getCameraRef = useRef(getCamera);
  getCameraRef.current = getCamera;
  const onZoomRef = useRef(onZoom);
  onZoomRef.current = onZoom;

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const handleWheel = (event: WheelEvent) => {
      if (!onZoomRef.current) return;
      event.preventDefault();
      event.stopPropagation();
      onZoomRef.current(event.deltaY);
    };
    element.addEventListener("wheel", handleWheel, { passive: false });
    return () => element.removeEventListener("wheel", handleWheel);
  }, []);

  useEffect(() => {
    let raf = 0;
    const quaternion = new THREE.Quaternion();
    const projected = new THREE.Vector3();
    const tick = () => {
      raf = requestAnimationFrame(tick);
      const camera = getCameraRef.current();
      if (!camera) return;
      camera.getWorldQuaternion(quaternion).invert();
      const next = {} as Record<ViewAxis, { x: number; y: number; z: number }>;
      let key = "";
      for (const { axis } of AXES) {
        projected.copy(AXIS_VECTORS[axis]).applyQuaternion(quaternion);
        const x = Math.round(projected.x * 100) / 100;
        const y = Math.round(-projected.y * 100) / 100;
        const z = Math.round(projected.z * 100) / 100;
        next[axis] = { x, y, z };
        key += `${axis}:${x},${y},${z};`;
      }
      if (key !== lastKeyRef.current) {
        lastKeyRef.current = key;
        setPositions(next);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  const screen = (axis: ViewAxis) => {
    const point = positions[axis];
    return {
      left: CENTER + point.x * RADIUS,
      top: CENTER + point.y * RADIUS,
      depth: point.z,
    };
  };

  return (
    <div
      ref={containerRef}
      className="orientation-gizmo"
      aria-label={t("3D orientation gizmo")}
      onPointerDown={(event) => {
        if ((event.target as HTMLElement).closest("button")) return;
        event.preventDefault();
        event.currentTarget.setPointerCapture(event.pointerId);
        dragRef.current = { x: event.clientX, y: event.clientY, pointerId: event.pointerId };
      }}
      onPointerMove={(event) => {
        const drag = dragRef.current;
        if (!drag || drag.pointerId !== event.pointerId) return;
        const dx = event.clientX - drag.x;
        const dy = event.clientY - drag.y;
        drag.x = event.clientX;
        drag.y = event.clientY;
        if (Math.abs(dx) + Math.abs(dy) > 0) onOrbit(dx, dy);
      }}
      onPointerUp={(event) => {
        if (dragRef.current?.pointerId === event.pointerId) {
          dragRef.current = null;
        }
      }}
      onPointerCancel={() => {
        dragRef.current = null;
      }}
    >
      <svg className="orientation-gizmo-lines" viewBox={`0 0 ${SIZE} ${SIZE}`} aria-hidden="true">
        {(["x", "y", "z"] as const).map((axisName) => {
          const axis = `+${axisName}` as ViewAxis;
          const end = screen(axis);
          const color = axisName === "x" ? "#ff5f7a" : axisName === "y" ? "#82d65f" : "#5b9dff";
          return (
            <line
              key={axisName}
              x1={CENTER}
              y1={CENTER}
              x2={end.left}
              y2={end.top}
              stroke={color}
              strokeWidth={2}
              strokeLinecap="round"
              opacity={end.depth > 0 ? 0.95 : 0.32}
            />
          );
        })}
      </svg>

      {AXES.map(({ axis, label, colorClass }) => {
        const point = screen(axis);
        const negative = axis.startsWith("-");
        return (
          <button
            key={axis}
            type="button"
            className={`orientation-axis axis-${colorClass}${negative ? " negative" : " positive"}${point.depth > 0 ? " front" : " back"}`}
            style={{
              left: point.left,
              top: point.top,
              zIndex: point.depth > 0 ? 4 : 2,
            }}
            title={t("View {label}", { label })}
            aria-label={t("View {label}", { label })}
            onPointerDown={(event) => event.stopPropagation()}
            onClick={(event) => {
              event.stopPropagation();
              onSnap(axis);
            }}
          >
            {label}
          </button>
        );
      })}

      {onReset && (
        <button
          type="button"
          className="orientation-center-btn"
          title={t("Frame view")}
          aria-label={t("Frame view")}
          onPointerDown={(event) => event.stopPropagation()}
          onClick={(event) => {
            event.stopPropagation();
            onReset();
          }}
        />
      )}
    </div>
  );
}
