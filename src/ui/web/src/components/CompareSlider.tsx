import { useCallback, useEffect, useRef, useState } from "react";
import { useWorkspace } from "../state/store";

interface CompareSliderProps {
  beforeUrl: string;
  afterUrl: string;
  beforeLabel?: string;
  afterLabel?: string;
}

export function CompareSlider({
  beforeUrl,
  afterUrl,
  beforeLabel,
  afterLabel,
}: CompareSliderProps) {
  const { t } = useWorkspace();
  const before = beforeLabel ?? t("Original");
  const after = afterLabel ?? t("Result");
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
    <div
      className="compare"
      ref={containerRef}
      onPointerDown={onPointerDown}
      role="slider"
      aria-label={t("Compare before and after")}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(ratio)}
      tabIndex={0}
      onKeyDown={(event) => {
        if (event.key === "ArrowLeft") {
          event.preventDefault();
          setRatio((value) => Math.max(0, value - 5));
        } else if (event.key === "ArrowRight") {
          event.preventDefault();
          setRatio((value) => Math.min(100, value + 5));
        } else if (event.key === "Home") {
          setRatio(0);
        } else if (event.key === "End") {
          setRatio(100);
        }
      }}
    >
      <img src={beforeUrl} alt={before} draggable={false} />
      <div className="compare-after" style={{ clipPath: `inset(0 0 0 ${ratio}%)` }}>
        <img src={afterUrl} alt={after} draggable={false} />
      </div>
      <span className="compare-label before">{before}</span>
      <span className="compare-label after">{after}</span>
      <div className="compare-handle" style={{ left: `${ratio}%` }} />
    </div>
  );
}
