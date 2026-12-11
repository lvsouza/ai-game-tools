import { useCallback, useEffect, useRef, useState } from "react";

interface CompareSliderProps {
  beforeUrl: string;
  afterUrl: string;
}

/** Draggable before/after comparison (original upload vs generated result). */
export function CompareSlider({ beforeUrl, afterUrl }: CompareSliderProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [ratio, setRatio] = useState(50);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    if (!dragging) return;
    const move = (clientX: number) => {
      const el = containerRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      setRatio(Math.min(100, Math.max(0, ((clientX - rect.left) / rect.width) * 100)));
    };
    const onPointerMove = (event: PointerEvent) => move(event.clientX);
    const onPointerUp = () => setDragging(false);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    return () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
    };
  }, [dragging]);

  const onPointerDown = useCallback(
    (event: React.PointerEvent) => {
      event.preventDefault();
      setDragging(true);
      const el = containerRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      setRatio(Math.min(100, Math.max(0, ((event.clientX - rect.left) / rect.width) * 100)));
    },
    []
  );

  return (
    <div className="compare" ref={containerRef} onPointerDown={onPointerDown}>
      {/* original underneath */}
      <img src={beforeUrl} alt="Original" draggable={false} />
      {/* result clipped to the right of the handle */}
      <div className="compare-after" style={{ clipPath: `inset(0 0 0 ${ratio}%)` }}>
        <img src={afterUrl} alt="Resultado" draggable={false} />
      </div>
      <span className="compare-label before">Original</span>
      <span className="compare-label after">Resultado</span>
      <div className="compare-handle" style={{ left: `${ratio}%` }} />
    </div>
  );
}
