import { useMemo, useState } from "react";
import {
  Check,
  CircleAlert,
  Cpu,
  Download,
  KeyRound,
  Monitor,
  Pause,
  Play,
  TriangleAlert,
  X,
  Zap,
} from "lucide-react";
import { formatDuration, formatSize } from "../../api/client";
import { useWorkspace } from "../../state/store";
import type { ToolConfig } from "../../types";
import { categoryAccent } from "../../tools/shared";
import {
  missingParts,
  sourceInstalled,
  sourceMissingSize,
  type RequirementSource,
} from "../../utils/dependencies";
import { iconFor } from "../ToolRail";
import type { ToolHardwareInfo } from "./hardware";

interface ToolCardProps {
  tool: ToolConfig;
  source?: RequirementSource;
  hardware: ToolHardwareInfo;
  shared: boolean;
}

function partLabel(part: string, t: (key: string) => string): string {
  if (part === "runtime") return t("Runtime");
  if (part === "models") return t("Models / data");
  return part;
}

function HardwareChip({ info }: { info: ToolHardwareInfo }) {
  const { t } = useWorkspace();
  let tone = "neutral";
  let icon = <Cpu size={11} />;
  let label = t("Runs on CPU");
  if (info.level === "browser") {
    icon = <Monitor size={11} />;
    label = t("Runs in your browser");
  } else if (info.level === "unavailable") {
    tone = "err";
    icon = <CircleAlert size={11} />;
    label = t("Needs a GPU");
  } else if (info.level === "limited") {
    tone = "warn";
    icon = <TriangleAlert size={11} />;
    label = t("Limited on this machine");
  } else if (info.level === "ready") {
    tone = "ok";
    icon = <Zap size={11} />;
    label = `${info.backend ? info.backend.toUpperCase() : "GPU"}${
      info.vramGb ? ` · ${info.vramGb} GB` : ""
    }`;
  }
  return (
    <span className={`ot-chip ${tone}`} title={info.hardware?.note}>
      {icon} {label}
    </span>
  );
}

/** One tool in the onboarding: hardware verdict plus download/progress. */
export function ToolCard({ tool, source, hardware, shared }: ToolCardProps) {
  const {
    dependencies,
    installDependency,
    pauseOperation,
    resumeOperation,
    cancelOperation,
    toast,
    t,
  } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tokenOpen, setTokenOpen] = useState(false);
  const [token, setToken] = useState("");

  const operations = dependencies?.operations || [];
  const queue = dependencies?.queue || [];
  const installable = dependencies?.installable ?? true;
  const embedded = Boolean(dependencies?.embedded);
  const depsLoaded = Boolean(dependencies);

  const depIds = useMemo(
    () => new Set((source?.dependencies || []).map((dep) => dep.id)),
    [source]
  );
  const activeOps = useMemo(
    () => operations.filter((op) => depIds.has(op.tool) && op.kind === "install"),
    [operations, depIds]
  );
  const queuedOps = useMemo(
    () => queue.filter((op) => depIds.has(op.tool) && op.kind === "install"),
    [queue, depIds]
  );

  const plan = useMemo(() => {
    if (!source) return [];
    const busyDeps = new Set([...activeOps, ...queuedOps].map((op) => op.tool));
    return source.dependencies
      .map((dep) => ({ dep, parts: missingParts(dep) }))
      .filter((item) => item.parts.length > 0 && !busyDeps.has(item.dep.id));
  }, [source, activeOps, queuedOps]);

  const tokenDep = plan.find(
    ({ dep, parts }) =>
      dep.requires_token &&
      dep.token_parts.some((part) => (parts as string[]).includes(part))
  )?.dep;

  const installed = source ? sourceInstalled(source) : false;
  const missingSize = source ? sourceMissingSize(source) : 0;
  const Icon = iconFor(tool.id, tool.ui?.icon);

  const start = async (withToken?: string) => {
    if (busy || plan.length === 0) return;
    if (tokenDep && !withToken) {
      setTokenOpen(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      for (const item of plan) {
        await installDependency(item.dep.id, {
          parts: item.parts,
          token: withToken,
        });
      }
      setTokenOpen(false);
      setToken("");
    } catch (exc) {
      const message = exc instanceof Error ? exc.message : String(exc);
      setError(message);
      toast(message, "error");
    } finally {
      setBusy(false);
    }
  };

  const run = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
    } catch (exc) {
      const message = exc instanceof Error ? exc.message : String(exc);
      setError(message);
      toast(message, "error");
    }
  };

  const totalBytes = activeOps.reduce((sum, op) => sum + (op.bytes_total || 0), 0);
  const percent = activeOps.length
    ? totalBytes
      ? activeOps.reduce(
          (sum, op) => sum + (op.progress || 0) * (op.bytes_total || 0),
          0
        ) / totalBytes
      : activeOps.reduce((sum, op) => sum + (op.progress || 0), 0) / activeOps.length
    : 0;
  const bytesDone = activeOps.reduce((sum, op) => sum + (op.bytes_done || 0), 0);
  const speed = activeOps.reduce((sum, op) => sum + (op.speed || 0), 0);
  const eta = Math.max(0, ...activeOps.map((op) => op.eta || 0)) || null;
  const paused = activeOps.length > 0 && activeOps.every((op) => op.status === "paused");

  const reason = hardware.vramShort
    ? t("Works best with {size} GB of VRAM.", { size: hardware.vramGb || 0 })
    : hardware.ramShort
      ? t("Works best with {size} GB of RAM.", { size: hardware.ramGb || 0 })
      : hardware.vendorMismatch
        ? t("NVIDIA support is best effort for this tool.")
        : null;

  return (
    <article className={`ot-card ot-card-${hardware.level}`}>
      <div className="ot-card-head">
        <span
          className="ot-icon"
          style={{
            color: categoryAccent(tool.category),
            borderColor: `color-mix(in srgb, ${categoryAccent(tool.category)} 35%, transparent)`,
            background: `color-mix(in srgb, ${categoryAccent(tool.category)} 14%, transparent)`,
          }}
        >
          <Icon size={16} />
        </span>
        <div className="ot-heading">
          <h4>{tool.label}</h4>
          <span className="ot-category">{tool.category}</span>
        </div>
        <HardwareChip info={hardware} />
      </div>

      <p className="ot-tagline">{tool.ui?.tagline || tool.description}</p>

      <div className="ot-meta">
        {source && missingSize > 0 && <span>{formatSize(missingSize)}</span>}
        {source && shared && (
          <span className="ot-chip tiny">{t("Shared models")}</span>
        )}
        {source && tokenDep && (
          <span className="ot-chip tiny token">
            <KeyRound size={10} /> {t("Token required")}
          </span>
        )}
      </div>

      {reason && hardware.level === "limited" && (
        <p className="ot-reason">
          <TriangleAlert size={12} /> {reason}
        </p>
      )}

      <div className="ot-actions">
        {!source ? (
          <span className="ot-note">{t("Runs in your browser. No download needed.")}</span>
        ) : !depsLoaded ? (
          <span className="ot-note">
            <span className="spinner" /> {t("Loading…")}
          </span>
        ) : installed ? (
          <span className="ot-installed">
            <Check size={13} /> {embedded ? t("Bundled") : t("Installed")}
          </span>
        ) : activeOps.length ? (
          <div className="ot-progress" aria-live="polite">
            <div className="ot-progress-head">
              <span>{paused ? t("Paused…") : t("Downloading…")}</span>
              <span>{Math.round(percent)}%</span>
            </div>
            <div className="ot-bar">
              <span style={{ width: `${Math.max(4, percent)}%` }} />
            </div>
            <div className="ot-progress-meta">
              {totalBytes > 0 && (
                <span>
                  {formatSize(bytesDone)} / {formatSize(totalBytes)}
                </span>
              )}
              {speed > 0 && <span>{formatSize(speed)}/s</span>}
              {eta && <span>~{formatDuration(eta)}</span>}
            </div>
            {activeOps.map((op) => (
              <div className="ot-op" key={op.id}>
                <span className="ot-op-label">
                  {(op.parts || []).map((part) => partLabel(String(part), t)).join(", ") ||
                    op.step}
                </span>
                <span className="ot-op-pct">{Math.round(op.progress || 0)}%</span>
                <button
                  type="button"
                  className="icon-btn"
                  title={op.status === "paused" ? t("Resume") : t("Pause")}
                  aria-label={op.status === "paused" ? t("Resume") : t("Pause")}
                  onClick={() =>
                    void run(() =>
                      op.status === "paused"
                        ? resumeOperation(op.id)
                        : pauseOperation(op.id)
                    )
                  }
                >
                  {op.status === "paused" ? <Play size={12} /> : <Pause size={12} />}
                </button>
                <button
                  type="button"
                  className="icon-btn danger"
                  title={t("Cancel")}
                  aria-label={t("Cancel")}
                  onClick={() => void run(() => cancelOperation(op.id))}
                >
                  <X size={12} />
                </button>
              </div>
            ))}
            {queuedOps.length > 0 && (
              <span className="ot-note">
                {t("{count} waiting in the queue", { count: queuedOps.length })}
              </span>
            )}
          </div>
        ) : queuedOps.length ? (
          <div className="ot-queued">
            <span className="ot-note">
              <span className="spinner" /> {t("In queue")}
            </span>
            <button
              type="button"
              className="icon-btn danger"
              title={t("Cancel")}
              aria-label={t("Cancel")}
              onClick={() => void run(() => cancelOperation(queuedOps[0].id))}
            >
              <X size={12} />
            </button>
          </div>
        ) : !installable ? (
          <span className="ot-note">
            {embedded ? t("Bundled") : t("Downloads are disabled in this environment.")}
          </span>
        ) : hardware.level === "unavailable" ? (
          <span className="ot-note warn">
            <CircleAlert size={12} /> {t("This tool needs a GPU.")}
          </span>
        ) : (
          <button
            type="button"
            className="btn primary small ot-download"
            disabled={busy}
            onClick={() => void start()}
          >
            {busy ? <span className="spinner" /> : <Download size={13} />}
            {missingSize > 0
              ? t("Download {size}", { size: formatSize(missingSize) })
              : t("Download")}
          </button>
        )}
      </div>

      {tokenOpen && tokenDep && (
        <div className="ot-token">
          <div className="ot-token-title">
            <KeyRound size={13} /> {t("External token required")}
          </div>
          <p>
            {tokenDep.token_hint ||
              t("Enter a token to download this model's weights.")}
          </p>
          {tokenDep.token_url && (
            <a href={tokenDep.token_url} target="_blank" rel="noreferrer">
              {t("Open model page / accept license")}
            </a>
          )}
          <input
            type="password"
            autoComplete="off"
            spellCheck={false}
            placeholder={t("hf_… (not saved)")}
            value={token}
            onChange={(event) => setToken(event.target.value)}
          />
          <div className="ot-token-actions">
            <button
              type="button"
              className="btn ghost small"
              onClick={() => {
                setTokenOpen(false);
                setToken("");
              }}
            >
              {t("Cancel")}
            </button>
            <button
              type="button"
              className="btn primary small"
              disabled={busy || !token}
              onClick={() => void start(token)}
            >
              <Download size={13} /> {t("Start download")}
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="error-banner ot-error">
          <CircleAlert size={14} /> {error}
        </div>
      )}
    </article>
  );
}
