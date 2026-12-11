import { lazy, Suspense } from "react";
import type { Model3DViewerProps } from "./Model3DViewer";

const Model3DViewer = lazy(() =>
  import("./Model3DViewer").then((module) => ({ default: module.Model3DViewer }))
);

/** Loads the three.js chunk only when a 3D result actually needs viewing. */
export function LazyModel3DViewer(props: Model3DViewerProps) {
  return (
    <Suspense
      fallback={
        <div className="viewer3d">
          <div className="empty-state" style={{ position: "absolute", inset: 0 }}>
            <span className="spinner large" style={{ color: "var(--accent-2)" }} />
            <span>Carregando visualizador 3D…</span>
          </div>
        </div>
      }
    >
      <Model3DViewer {...props} />
    </Suspense>
  );
}
