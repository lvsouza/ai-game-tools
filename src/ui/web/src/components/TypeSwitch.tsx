import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { useWorkspace } from "../state/store";
import { iconFor } from "./ToolRail";

/** Central segmented switch between the three workspace content types. */
export function TypeSwitch() {
  const { config, activeType, setToolType, toolReadiness, isToolReady, t } = useWorkspace();
  const types = config?.types || [];
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [indicator, setIndicator] = useState<{ left: number; width: number } | null>(null);

  const measure = useCallback(() => {
    const container = containerRef.current;
    if (!container || !types.length) {
      setIndicator(null);
      return;
    }
    const containerRect = container.getBoundingClientRect();
    const style = window.getComputedStyle(container);
    const borderLeft = parseFloat(style.borderLeftWidth) || 0;
    const borderRight = parseFloat(style.borderRightWidth) || 0;
    const innerWidth = Math.max(0, containerRect.width - borderLeft - borderRight);
    if (innerWidth <= 0) {
      setIndicator(null);
      return;
    }
    const index = Math.max(
      0,
      types.findIndex((type) => type.id === activeType)
    );
    const width = innerWidth / types.length;
    const left = width * index;
    setIndicator((current) => {
      if (
        current &&
        Math.abs(current.left - left) < 0.01 &&
        Math.abs(current.width - width) < 0.01
      ) {
        return current;
      }
      return { left, width };
    });
  }, [activeType, types]);

  useLayoutEffect(() => {
    measure();
  }, [measure, types.length]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const observer = new ResizeObserver(() => measure());
    observer.observe(container);
    window.addEventListener("resize", measure);
    let alive = true;
    if (document.fonts?.ready) {
      void document.fonts.ready.then(() => {
        if (alive) measure();
      });
    }
    return () => {
      alive = false;
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [measure]);

  if (!types.length) return null;

  const activeIndex = Math.max(
    0,
    types.findIndex((type) => type.id === activeType)
  );
  const readyByType = new Map(
    types.map((type) => [
      type.id,
      toolReadiness === null ||
        type.tools.some((id) => {
          const tool = config?.tools?.[id];
          return !!tool && !tool.ui?.hidden && isToolReady(id);
        }),
    ])
  );
  const orderedReady = types.filter((type) => readyByType.get(type.id));

  const move = (direction: 1 | -1) => {
    if (orderedReady.length < 2) return;
    const currentPos = orderedReady.findIndex((type) => type.id === activeType);
    const base = currentPos < 0 ? 0 : currentPos;
    const next = orderedReady[(base + direction + orderedReady.length) % orderedReady.length];
    if (next) setToolType(next.id);
  };

  return (
    <div
      className="type-switch"
      role="radiogroup"
      aria-label={t("Content type")}
      ref={containerRef}
      style={
        {
          "--type-index": activeIndex,
          "--type-count": types.length,
          ...(indicator
            ? {
                "--indicator-x": `${indicator.left}px`,
                "--indicator-width": `${indicator.width}px`,
              }
            : {}),
        } as CSSProperties
      }
    >
      <span className="type-switch-indicator" aria-hidden="true" />
      {types.map((type) => {
        const Icon = iconFor(type.id, type.icon);
        const active = activeType === type.id;
        const ready = readyByType.get(type.id) !== false;
        return (
          <button
            key={type.id}
            type="button"
            role="radio"
            aria-checked={active}
            disabled={!ready}
            className={`type-switch-btn${active ? " active" : ""}`}
            title={ready ? type.label : t("{label}: no tool ready", { label: type.label })}
            onClick={() => setToolType(type.id)}
            onKeyDown={(event) => {
              if (event.key === "ArrowRight" || event.key === "ArrowDown") {
                event.preventDefault();
                move(1);
              } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
                event.preventDefault();
                move(-1);
              }
            }}
          >
            <span className="type-switch-icon">
              <Icon size={15} />
            </span>
            <span>{type.label}</span>
          </button>
        );
      })}
    </div>
  );
}
