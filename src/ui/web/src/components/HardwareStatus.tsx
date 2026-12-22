import { useEffect, useState } from "react";
import { Cpu, X } from "lucide-react";
import { api, formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import type { SystemMetrics } from "../types";

const POLL_MS = 2000;

/** Header button + popover with live CPU/GPU/RAM/VRAM usage. */
export function HardwareStatus() {
  const { t } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    const load = async () => {
      try {
        const data = await api.getSystemMetrics();
        if (!alive) return;
        setMetrics(data);
        setError(null);
      } catch (err) {
        if (alive) setError(err instanceof Error ? err.message : String(err));
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onMouseDown = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest(".hardware-popover") || target?.closest("[data-hardware-toggle]")) {
        return;
      }
      setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const gpu = metrics?.gpu;
  const vramPercent =
    gpu?.vram_used != null && gpu?.vram_total
      ? (gpu.vram_used / gpu.vram_total) * 100
      : null;
  const gpuDetail = gpu?.available
    ? [gpu.name, gpu.temperature != null ? `${Math.round(gpu.temperature)} °C` : null]
        .filter(Boolean)
        .join(" · ")
    : t("Unavailable");

  return (
    <div className="hardware-anchor">
      <button
        type="button"
        className={`topbar-btn${open ? " open" : ""}`}
        onClick={() => setOpen((value) => !value)}
        title={t("Hardware")}
        aria-expanded={open}
        data-hardware-toggle
      >
        <Cpu size={16} />
      </button>
      {open && (
        <div className="popover hardware-popover">
          <div className="queue-head">
            <span>{t("Hardware")}</span>
            <button type="button" className="icon-btn" onClick={() => setOpen(false)}>
              <X size={15} />
            </button>
          </div>
          <div className="hardware-body">
            {error && !metrics && <div className="queue-empty">{error}</div>}
            {!metrics && !error && (
              <div className="queue-empty">
                <span className="spinner" /> {t("Loading…")}
              </div>
            )}
            {metrics && (
              <>
                <div className="hw-group">
                  <MeterRow
                    label="CPU"
                    percent={metrics.cpu?.usage ?? null}
                    detail={
                      [
                        metrics.cpu?.name,
                        metrics.cpu?.temperature != null
                          ? `${Math.round(metrics.cpu.temperature)} °C`
                          : null,
                        metrics.cpu?.cores
                          ? t("{count} cores", { count: metrics.cpu.cores })
                          : null,
                      ]
                        .filter(Boolean)
                        .join(" · ") || undefined
                    }
                  />
                  <MeterRow
                    label="RAM"
                    percent={metrics.ram?.percent ?? null}
                    detail={
                      metrics.ram
                        ? `${formatSize(metrics.ram.used)} / ${formatSize(metrics.ram.total)}`
                        : t("Unavailable")
                    }
                  />
                </div>
                <div className="hw-group">
                  <MeterRow
                    label="GPU"
                    percent={gpu?.available ? gpu.usage ?? null : null}
                    detail={gpuDetail}
                  />
                  <MeterRow
                    label="VRAM"
                    percent={vramPercent}
                    detail={
                      gpu?.vram_used != null && gpu?.vram_total
                        ? `${formatSize(gpu.vram_used)} / ${formatSize(gpu.vram_total)}`
                        : t("Unavailable")
                    }
                  />
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function MeterRow({
  label,
  percent,
  detail,
}: {
  label: string;
  percent: number | null;
  detail?: string;
}) {
  const clamped = percent == null ? null : Math.max(0, Math.min(100, percent));
  const level = clamped == null ? "" : clamped >= 85 ? " hot" : clamped >= 60 ? " warm" : "";
  return (
    <div className="hw-row">
      <div className="hw-head">
        <span className="hw-label">{label}</span>
        <span className="hw-value">{clamped == null ? "—" : `${Math.round(clamped)}%`}</span>
      </div>
      <div className={`hw-bar${level}`}>
        <span style={{ width: `${clamped ?? 0}%` }} />
      </div>
      {detail && <div className="hw-detail">{detail}</div>}
    </div>
  );
}
