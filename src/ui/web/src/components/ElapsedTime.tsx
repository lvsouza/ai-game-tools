import { useEffect, useState } from "react";
import { Clock } from "lucide-react";

type TimeValue = string | number | null | undefined;

function toMillis(value: TimeValue): number | null {
  if (value === null || value === undefined || value === "") return null;
  const millis = typeof value === "number" ? value : new Date(value).getTime();
  return Number.isNaN(millis) ? null : millis;
}

function elapsedLabel(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const rest = total % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
  }
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

interface ElapsedTimeProps {
  started: TimeValue;
  finished?: TimeValue;
  /** Shows the clock glyph next to the value (default: true). */
  showIcon?: boolean;
  className?: string;
}

/**
 * Live "time running" indicator for a generation. Ticks every second while the
 * job has no finish time and freezes on the final duration afterwards.
 */
export function ElapsedTime({
  started,
  finished,
  showIcon = true,
  className,
}: ElapsedTimeProps) {
  const start = toMillis(started);
  const end = toMillis(finished);
  const live = start !== null && end === null;
  const now = useNow(live);

  if (start === null) return null;
  const seconds = Math.max(0, Math.round(((end ?? now) - start) / 1000));

  return (
    <span
      className={`elapsed-time${className ? ` ${className}` : ""}`}
      title={live ? elapsedLabel(seconds) : undefined}
    >
      {showIcon && <Clock size={12} aria-hidden="true" />}
      <span className="elapsed-time-value">{elapsedLabel(seconds)}</span>
    </span>
  );
}
