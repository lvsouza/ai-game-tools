import { useWorkspace } from "../state/store";
import type { JobProgress } from "../types";

/** Human readable remaining time ("45s", "2m 10s", "1h 05m"). */
export function formatEta(seconds?: number | null): string | null {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds <= 0) {
    return null;
  }
  const total = Math.round(seconds);
  if (total < 60) return `${total}s`;
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  if (minutes < 60) return rest ? `${minutes}m ${rest}s` : `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  const tail = minutes % 60;
  return tail ? `${hours}h ${String(tail).padStart(2, "0")}m` : `${hours}h`;
}

/**
 * Thin progress bar with the current phase and an ETA. Renders nothing when
 * the job has no progress yet (queued jobs, engines without progress output).
 */
export function JobProgressBar({
  progress,
  compact = false,
}: {
  progress?: JobProgress | null;
  compact?: boolean;
}) {
  const { t } = useWorkspace();
  if (!progress) return null;
  const percent =
    typeof progress.percent === "number"
      ? Math.max(0, Math.min(100, progress.percent))
      : null;
  const indeterminate = progress.indeterminate === true || percent === null;
  const eta = formatEta(progress.eta);
  const step =
    progress.step !== null && progress.step !== undefined && progress.steps
      ? t("Step {step}/{total}", { step: progress.step, total: progress.steps })
      : null;
  const phase = progress.phase || t("Generating…");

  return (
    <div
      className={`job-progress${compact ? " compact" : ""}${indeterminate ? " indeterminate" : ""}`}
      role="status"
      aria-live="polite"
    >
      <div className="job-progress-head">
        <span className="job-progress-phase" title={phase}>
          {phase}
        </span>
        {percent !== null && <span className="job-progress-pct">{Math.round(percent)}%</span>}
      </div>
      <div className="job-progress-bar">
        <span style={{ width: indeterminate ? "35%" : `${Math.max(2, percent)}%` }} />
      </div>
      {(step || eta) && (
        <div className="job-progress-meta">
          {step && <span>{step}</span>}
          {eta && <span>{t("ETA {time}", { time: eta })}</span>}
        </div>
      )}
    </div>
  );
}
