import { useEffect, useMemo, useRef, useState } from "react";
import { api, formatDuration, formatSize } from "../api/client";
import { LOCALES } from "../i18n";
import { useWorkspace } from "../state/store";
import { iconFor } from "./ToolRail";
import {
  IconAlert,
  IconCheck,
  IconDownload,
  IconInfo,
  IconLoader,
  IconRefresh,
  IconTrash,
  IconX,
} from "./icons";
import type {
  DependenciesStatus,
  DependencyOperation,
  DependencyPartStatus,
  DependencyTool,
  HealthInfo,
} from "../types";

const PART_LABEL: Record<string, string> = {
  runtime: "Runtime",
  models: "Models / data",
};

function modeLabel(
  mode: string | undefined,
  embedded: boolean | undefined,
  t: (key: string) => string
): string {
  if (mode === "appimage") {
    return embedded ? "AppImage (offline)" : t("AppImage (on-demand downloads)");
  }
  if (mode === "container") return t("Container (on-demand downloads)");
  return "—";
}

function formatSpeed(value?: number): string {
  if (!value || value <= 0) return "";
  return `${formatSize(Math.round(value))}/s`;
}

function statusLabel(status: DependencyPartStatus | string): string {
  switch (status) {
    case "installed":
      return "Installed";
    case "embedded":
      return "Bundled";
    case "partial":
      return "Partial";
    case "missing":
      return "Not installed";
    case "not-required":
      return "Not required";
    default:
      return status;
  }
}

function statusIcon(status: DependencyPartStatus | string) {
  if (status === "installed" || status === "embedded") return <IconCheck size={14} />;
  if (status === "partial") return <IconAlert size={14} />;
  if (status === "missing") return <IconDownload size={14} />;
  return <IconInfo size={14} />;
}

export function SettingsModal() {
  const {
    config,
    toast,
    dependencies: depsStatus,
    dependenciesLoading,
    dependenciesError,
    refreshDependencies,
    installDependency,
    removeDependency,
    cancelDependency,
    cancelOperation,
    pauseDependency,
    resumeDependency,
    settingsOpen: open,
    settingsTab: tab,
    setSettingsTab: setTab,
    closeSettings,
    locale,
    setLocale,
    t,
  } = useWorkspace();
  const onClose = closeSettings;
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [namingAuto, setNamingAuto] = useState(true);
  const [namingBusy, setNamingBusy] = useState(false);
  const deps = {
    status: depsStatus,
    loading: dependenciesLoading,
    error: dependenciesError,
    refresh: refreshDependencies,
    install: installDependency,
    remove: removeDependency,
    cancel: cancelDependency,
    cancelOperation,
    pause: pauseDependency,
    resume: resumeDependency,
  };
  const closeRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", onKey);
    };
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    setHealthError(null);
    api
      .getHealth()
      .then((data) => {
        if (alive) setHealth(data);
      })
      .catch((error) => {
        if (alive) setHealthError(error instanceof Error ? error.message : String(error));
      });
    api
      .getUiState()
      .then((state) => {
        if (alive) setNamingAuto(state.naming?.auto !== false);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [open]);

  const uiToolLabels = useMemo(() => {
    const labels: Record<string, string> = {};
    for (const [id, tool] of Object.entries(config?.tools || {})) {
      labels[id] = tool.label;
    }
    return labels;
  }, [config]);

  if (!open) return null;

  const isAppImage = deps.status?.mode === "appimage" || health?.mode === "appimage";
  const embedded = Boolean(deps.status?.embedded ?? health?.embedded ?? isAppImage);
  const installable = Boolean(deps.status?.installable ?? health?.installable ?? !embedded);
  const summary = deps.status
    ? {
        total: deps.status.tools.length,
        installed: deps.status.tools.filter(
          (tool) => tool.status === "installed" || tool.status === "embedded"
        ).length,
        missing: deps.status.tools.filter(
          (tool) => tool.status === "missing" || tool.status === "partial"
        ).length,
        active: deps.status.active ? 1 : 0,
      }
    : health?.dependencies;
  const disk = health?.disk;
  const device = health?.device;

  const run = async (
    action: Promise<DependenciesStatus>,
    success: string
  ): Promise<void> => {
    try {
      await action;
      toast(success, "ok");
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  };

  const toggleNaming = async (next: boolean): Promise<void> => {
    if (namingBusy) return;
    setNamingAuto(next);
    setNamingBusy(true);
    try {
      await api.updateUiState({ naming: { auto: next } });
      toast(
        next
          ? t("Automatic job and asset naming enabled.")
          : t("Automatic naming disabled."),
        "ok"
      );
    } catch (error) {
      setNamingAuto(!next);
      toast(error instanceof Error ? error.message : String(error), "error");
    } finally {
      setNamingBusy(false);
    }
  };

  const localai = deps.status?.tools.find((item) => item.id === "localai");
  const qwen3 = deps.status?.tools.find((item) => item.id === "qwen3");
  const ready = (dep: typeof localai) =>
    Boolean(dep && (dep.status === "installed" || dep.status === "embedded"));
  const namingInstalled = ready(localai) && ready(qwen3);

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="settings-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-title"
      >
        <header className="settings-head">
          <div>
            <h2 id="settings-title" className="settings-title">
              {t("Settings")}
            </h2>
            <p className="settings-subtitle">
              {t("General details and external dependencies running locally.")}
            </p>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="icon-btn"
            onClick={onClose}
            title={t("Close (Esc)")}
            aria-label={t("Close settings")}
          >
            <IconX size={17} />
          </button>
        </header>

        <div className="settings-tabs" role="tablist" aria-label={t("Settings sections")}>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "general"}
            className={`settings-tab${tab === "general" ? " active" : ""}`}
            onClick={() => setTab("general")}
          >
            {t("General")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "tools"}
            className={`settings-tab${tab === "tools" ? " active" : ""}`}
            onClick={() => setTab("tools")}
          >
            {t("Tools")}
            {summary && summary.missing > 0 && (
              <span className="settings-tab-badge">{summary.missing}</span>
            )}
          </button>
        </div>

        <div className="settings-body">
          {tab === "general" ? (
            <section className="settings-section" aria-label={t("General details")}>
              <div className="settings-card">
                <h3>
                  <IconInfo size={15} /> {t("Application")}
                </h3>
                <dl className="settings-kv">
                  <div>
                    <dt>{t("Catalog version")}</dt>
                    <dd>{config?.version || health?.version || "—"}</dd>
                  </div>
                  <div>
                    <dt>{t("Mode")}</dt>
                    <dd>{modeLabel(deps.status?.mode || health?.mode, embedded, t)}</dd>
                  </div>
                  <div>
                    <dt>{t("Server")}</dt>
                    <dd className={health?.ok ? "ok" : "err"}>
                      {health?.ok
                        ? t("online")
                        : healthError
                          ? t("unavailable")
                          : t("checking…")}
                    </dd>
                  </div>
                  <div>
                    <dt>Endpoint</dt>
                    <dd className="mono">{window.location.origin}</dd>
                  </div>
                  <div>
                    <dt>{t("Tools in catalog")}</dt>
                    <dd>{health?.tools_count ?? (config ? Object.keys(config.tools).length : "—")}</dd>
                  </div>
                </dl>
              </div>

              <div className="settings-card">
                <h3>{t("Workspace and data")}</h3>
                <dl className="settings-kv">
                  <div>
                    <dt>Workspace</dt>
                    <dd className="mono">{health?.workspace || config?.workspace || "—"}</dd>
                  </div>
                  <div>
                    <dt>Uploads</dt>
                    <dd className="mono">{health?.uploads_dir || config?.uploads_dir || "—"}</dd>
                  </div>
                  <div>
                    <dt>{t("Outputs")}</dt>
                    <dd className="mono">{health?.outputs_dir || config?.outputs_dir || "—"}</dd>
                  </div>
                  <div>
                    <dt>{t("State")}</dt>
                    <dd className="mono">{health?.data_dir || deps.status?.data_dir || "—"}</dd>
                  </div>
                  <div>
                    <dt>Runtimes</dt>
                    <dd className="mono">{health?.runtimes_dir || deps.status?.runtimes_dir || "—"}</dd>
                  </div>
                </dl>
              </div>

              <div className="settings-card">
                <h3>{t("Language")}</h3>
                <p className="muted">
                  {t("Interface language")}: English is the default; Brazilian Portuguese is
                  available for the web interface.
                </p>
                <div className="settings-language-options">
                  {LOCALES.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className={`settings-language-option${locale === item.id ? " active" : ""}`}
                      onClick={() => setLocale(item.id)}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="settings-card">
                <h3>{t("Job and asset naming")}</h3>
                <label className="settings-toggle">
                  <input
                    type="checkbox"
                    checked={namingAuto}
                    disabled={namingBusy}
                    onChange={(event) => void toggleNaming(event.target.checked)}
                  />
                  <span>
                    <b>{t("Name automatically with local AI")}</b>
                    <span className="muted">
                      {t(
                        "After generating the asset, uses the local Qwen3-4B to create English (snake_case) names for the job and for each asset. When off or without the packages, names follow the current behavior."
                      )}
                    </span>
                  </span>
                </label>
                {installable && (
                  <p className="settings-hint">
                    {namingInstalled
                      ? t("Local AI runtime and Qwen3-4B installed.")
                      : t("Local AI runtime or Qwen3-4B not installed — download them in Settings → Tools.")}
                  </p>
                )}
              </div>

              <div className="settings-card">
                <h3>{t("Storage")}</h3>
                {disk ? (
                  <>
                    <div className="disk-bar" aria-hidden="true">
                      <span
                        style={{
                          width: `${Math.min(100, Math.max(0, (disk.used / Math.max(1, disk.total)) * 100))}%`,
                        }}
                      />
                    </div>
                    <dl className="settings-kv">
                      <div>
                        <dt>{t("Free")}</dt>
                        <dd className="ok">{formatSize(disk.free)}</dd>
                      </div>
                      <div>
                        <dt>{t("In use")}</dt>
                        <dd>
                          {formatSize(disk.used)} / {formatSize(disk.total)}
                        </dd>
                      </div>
                      <div>
                        <dt>{t("Installed dependencies")}</dt>
                        <dd>
                          {summary ? `${summary.installed}/${summary.total}` : "—"}
                        </dd>
                      </div>
                    </dl>
                  </>
                ) : (
                  <p className="muted">{t("Disk information unavailable.")}</p>
                )}
              </div>

              <div className="settings-card">
                <h3>{t("Device")}</h3>
                <dl className="settings-kv">
                  <div>
                    <dt>GPU</dt>
                    <dd className={device?.gpu ? "ok" : "warn"}>
                      {device?.gpu
                        ? t("available ({vendor})", {
                            vendor:
                              device.vendor === "nvidia"
                                ? "NVIDIA/CUDA"
                                : device.vendor === "amd"
                                  ? "AMD/ROCm"
                                  : "GPU",
                          })
                        : t("not detected")}
                    </dd>
                  </div>
                  <div>
                    <dt>/dev/kfd (AMD)</dt>
                    <dd className="mono">{device?.kfd ? "ok" : t("absent")}</dd>
                  </div>
                  <div>
                    <dt>/dev/dri</dt>
                    <dd className="mono">{device?.dri ? "ok" : t("absent")}</dd>
                  </div>
                  <div>
                    <dt>/dev/nvidiactl</dt>
                    <dd className="mono">{device?.nvidia ? "ok" : t("absent")}</dd>
                  </div>
                  <div>
                    <dt>{t("GPU architecture")}</dt>
                    <dd className="mono">{device?.arch || device?.gpu_arch || "—"}</dd>
                  </div>
                </dl>
              </div>

              <div className="settings-note">
                <b>{t("Single queue.")}</b>{" "}
                {t(
                  "All jobs (UI and CLI) are serialized — there are never two tools using the GPU at the same time. Credits, models and licenses are in"
                )}{" "}
                <code>NOTICE.md</code>.
              </div>
            </section>
          ) : (
            <section className="settings-section" aria-label={t("Tool dependencies")}>
              <div className="settings-tools-head">
                <div>
                  <h3>{t("External dependencies")}</h3>
                  <p className="muted">
                    {t(
                      "Download only the runtime and weights of the tool you are going to use. Nothing from third parties is bundled in this installation."
                    )}
                  </p>
                </div>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => void deps.refresh()}
                  disabled={deps.loading}
                >
                  <IconRefresh size={14} /> {t("Refresh")}
                </button>
              </div>

              {embedded && (
                <div className="settings-note">
                  {t(
                    "This AppImage already includes runtimes, weights and the animation catalog. Download actions are disabled."
                  )}
                </div>
              )}

              {deps.error && (
                <div className="error-banner">
                  <IconAlert size={15} /> {deps.error}
                </div>
              )}

              {!deps.status && deps.loading && (
                <div className="settings-loading">
                  <span className="spinner" /> {t("Loading dependencies…")}
                </div>
              )}

              {deps.status && (
                <DownloadManager
                  active={deps.status.active}
                  queue={deps.status.queue || []}
                  labels={Object.fromEntries(
                    (deps.status.tools || []).map((item) => [item.id, item.label])
                  )}
                  onPause={(id) => run(deps.pause(id), t("Download paused."))}
                  onResume={(id) => run(deps.resume(id), t("Download resumed."))}
                  onCancel={(id) => run(deps.cancel(id), t("Cancellation requested."))}
                  onCancelQueued={(opId) =>
                    run(deps.cancelOperation(opId), t("Operation removed from the queue."))
                  }
                />
              )}

              {deps.status?.tools.map((tool) => (
                <DependencyCard
                  key={tool.id}
                  tool={tool}
                  active={deps.status?.active || null}
                  queued={(deps.status?.queue || []).find((op) => op.tool === tool.id) || null}
                  lastOp={(deps.status?.history || []).find((op) => op.tool === tool.id) || null}
                  installable={installable}
                  uiToolLabels={uiToolLabels}
                  onInstall={(id, parts, token, mirror) =>
                    run(deps.install(id, { parts, token, mirror }), t("Download started."))
                  }
                  onRemove={(id, parts) =>
                    run(deps.remove(id, parts), t("Removal started."))
                  }
                  onCancel={(id) => run(deps.cancel(id), t("Cancellation requested."))}
                  onPause={(id) => run(deps.pause(id), t("Download paused."))}
                  onResume={(id) => run(deps.resume(id), t("Download resumed."))}
                />
              ))}

              {deps.status && deps.status.tools.length === 0 && (
                <p className="muted">{t("No dependency registered in this environment.")}</p>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

interface DownloadManagerProps {
  active: DependencyOperation | null;
  queue: DependencyOperation[];
  labels: Record<string, string>;
  onPause: (id: string) => void;
  onResume: (id: string) => void;
  onCancel: (id: string) => void;
  onCancelQueued: (opId: string) => void;
}

function DownloadManager({
  active,
  queue,
  labels,
  onPause,
  onResume,
  onCancel,
  onCancelQueued,
}: DownloadManagerProps) {
  const { t } = useWorkspace();
  if (!active && queue.length === 0) return null;
  const label = (id: string) => labels[id] || id;
  const paused = active?.status === "paused";
  return (
    <div className="dep-manager" aria-label={t("Download manager")}>
      {active && (
        <div className="dep-manager-active" aria-live="polite">
          <div className="dep-manager-top">
            <span className="dep-manager-title">
              <IconLoader size={14} />{" "}
              {active.kind === "remove"
                ? t("Removing")
                : paused
                  ? t("Paused")
                  : t("Downloading")}{" "}
              {label(active.tool)}
            </span>
            <span className="dep-manager-pct">{Math.round(active.progress || 0)}%</span>
          </div>
          <div className="dep-progress-bar">
            <span style={{ width: `${Math.max(4, active.progress || 0)}%` }} />
          </div>
          <div className="dep-manager-meta">
            <span>{active.step || t("preparing")}</span>
            {active.speed ? <span>{formatSpeed(active.speed)}</span> : null}
            {active.eta ? <span>~{formatDuration(active.eta)}</span> : null}
          </div>
          <div className="dep-progress-actions">
            {paused ? (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => onResume(active.tool)}
              >
                <IconRefresh size={13} /> {t("Resume")}
              </button>
            ) : (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => onPause(active.tool)}
              >
                <IconLoader size={13} /> {t("Pause")}
              </button>
            )}
            <button type="button" className="btn ghost small" onClick={() => onCancel(active.tool)}>
              <IconX size={13} /> {t("Cancel")}
            </button>
          </div>
        </div>
      )}
      {queue.length > 0 && (
        <ul className="dep-manager-queue">
          {queue.map((op, index) => (
            <li key={op.id}>
              <span className="dep-manager-pos">{index + 1}</span>
              <span className="dep-manager-name">{label(op.tool)}</span>
              <span className="dep-manager-kind">
                {op.kind === "remove" ? t("removal") : t("download")}
              </span>
              <button
                type="button"
                className="btn ghost small"
                onClick={() => onCancelQueued(op.id)}
              >
                <IconX size={13} /> {t("Remove")}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

interface DependencyCardProps {
  tool: DependencyTool;
  active: DependencyOperation | null;
  queued: DependencyOperation | null;
  lastOp: DependencyOperation | null;
  installable: boolean;
  uiToolLabels: Record<string, string>;
  onInstall: (id: string, parts: string, token?: string, mirror?: boolean) => Promise<void>;
  onRemove: (id: string, parts: string, purge?: boolean) => Promise<void>;
  onCancel: (id: string) => Promise<void>;
  onPause: (id: string) => Promise<void>;
  onResume: (id: string) => Promise<void>;
}

function DependencyCard({
  tool,
  active,
  queued,
  lastOp,
  installable,
  uiToolLabels,
  onInstall,
  onRemove,
  onCancel,
  onPause,
  onResume,
}: DependencyCardProps) {
  const { t } = useWorkspace();
  const [tokenParts, setTokenParts] = useState<string | null>(null);
  const [token, setToken] = useState("");
  const [mirror, setMirror] = useState(false);
  const [busy, setBusy] = useState(false);
  const Icon = iconFor(tool.id, tool.icon);
  const runtime = tool.parts.runtime;
  const models = tool.parts.models;
  const busyOther = Boolean(
    active &&
      active.tool !== tool.id &&
      ["queued", "running", "paused"].includes(active.status)
  );
  const isActive = Boolean(
    active && active.tool === tool.id && ["queued", "running", "paused"].includes(active.status)
  );
  const isPaused = Boolean(isActive && active?.status === "paused");
  const isQueued = Boolean(!isActive && queued);
  const activeFailed = Boolean(
    !isActive && lastOp && lastOp.tool === tool.id && lastOp.status === "error"
  );
  const needsRuntime = Boolean(
    runtime?.required && !["installed", "embedded"].includes(runtime.status)
  );
  const needsModels = Boolean(
    models?.required && !["installed", "embedded"].includes(models.status)
  );
  const tokenForModels = Boolean(
    tool.requires_token && tool.token_parts.includes("models")
  );

  const requestInstall = (parts: string) => {
    if (busy || busyOther || isActive || isQueued) return;
    if (tokenForModels && parts.split(",").includes("models")) {
      setTokenParts(parts);
      return;
    }
    setBusy(true);
    void onInstall(tool.id, parts).finally(() => setBusy(false));
  };

  const confirmTokenInstall = () => {
    if (!tokenParts) return;
    setBusy(true);
    void onInstall(tool.id, tokenParts, token || undefined, mirror)
      .then(() => {
        setTokenParts(null);
        setToken("");
        setMirror(false);
      })
      .finally(() => setBusy(false));
  };

  const installedParts = [
    runtime?.required && ["installed", "embedded"].includes(runtime.status) ? "runtime" : null,
    models?.required && ["installed", "embedded"].includes(models.status) ? "models" : null,
  ].filter(Boolean) as string[];

  const removeParts = () => {
    if (busy || busyOther || isActive || isQueued) return;
    const parts = installedParts.join(",");
    if (!parts) return;
    if (!window.confirm(t("Remove {tool} ({parts})? The downloaded files will be deleted.", { tool: tool.label, parts }))) {
      return;
    }
    setBusy(true);
    void onRemove(tool.id, parts, true).finally(() => setBusy(false));
  };

  return (
    <article className={`dependency-card dep-status-${tool.status}`}>
      <div className="dep-top">
        <span className="dep-icon">
          <Icon size={18} />
        </span>
        <div className="dep-heading">
          <div className="dep-title-row">
            <h4>{tool.label}</h4>
            <span className={`dep-status ${
              isActive || isQueued ? "warn" :
              tool.status === "installed" || tool.status === "embedded" ? "ok" :
              tool.status === "partial" ? "warn" : "missing"
            }`}>
              {isActive ? (
                isPaused ? t("Paused") : t("Downloading")
              ) : isQueued ? (
                t("In queue")
              ) : (
                <>
                  {statusIcon(tool.status)} {t(statusLabel(tool.status))}
                </>
              )}
            </span>
          </div>
          <p className="dep-desc">{tool.description}</p>
          {tool.requires && tool.requires.length > 0 && (
            <p className="dep-requires">
              {t("Requires: {tools}", { tools: tool.requires.join(", ") })}
            </p>
          )}
          {tool.ui_tools.length > 0 && (
            <div className="dep-chips">
              {tool.ui_tools.map((id) => (
                <span key={id} className="dep-chip">
                  {uiToolLabels[id] || id}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="dep-meta">
        {tool.model?.name && (
          <div>
            <span>{t("Model")}</span>
            <b>{tool.model.name}</b>
          </div>
        )}
        {tool.model?.license && (
          <div>
            <span>{t("License")}</span>
            <b>{tool.model.license}</b>
          </div>
        )}
        {tool.model?.repo && (
          <div>
            <span>{t("Source")}</span>
            <a href={tool.model.repo} target="_blank" rel="noreferrer">
              {tool.model.repo.replace(/^https?:\/\//, "")}
            </a>
          </div>
        )}
      </div>

      <div className="dep-parts">
        {(["runtime", "models"] as const).map((key) => {
          const part = tool.parts[key];
          if (!part?.required) return null;
          return (
            <div className="dep-part" key={key}>
              <span className={`dep-dot ${part.status}`} />
              <span className="dep-part-label">{part.label || t(PART_LABEL[key])}</span>
              <span className="dep-part-size">{formatSize(part.size || 0)}</span>
              <span className="dep-part-state">{t(statusLabel(part.status))}</span>
              {part.status === "partial" && part.missing?.length ? (
                <span className="dep-part-missing" title={part.missing.join("\n")}>
                  {t("{count} missing", { count: part.missing.length })}
                </span>
              ) : null}
            </div>
          );
        })}
        {tool.total_size > 0 && (
          <div className="dep-total">
            {t("Package total:")} <b>{formatSize(tool.total_size)}</b>
          </div>
        )}
      </div>

      {isActive && active && (
        <div className="dep-progress" aria-live="polite">
          <div className="dep-progress-head">
            <span>
              {active.kind === "remove"
                ? t("Removing…")
                : isPaused
                  ? t("Paused…")
                  : t("Downloading…")}
            </span>
            <span>{Math.round(active.progress || 0)}%</span>
          </div>
          <div className="dep-progress-bar">
            <span style={{ width: `${Math.max(4, active.progress || 0)}%` }} />
          </div>
          <div className="dep-progress-meta">
            {active.bytes_total ? (
              <span>
                {formatSize(active.bytes_done || 0)} / {formatSize(active.bytes_total)}
              </span>
            ) : null}
            {active.speed ? <span>{formatSpeed(active.speed)}</span> : null}
            {active.eta ? <span>~{formatDuration(active.eta)}</span> : null}
          </div>
          <div className="dep-progress-step">{active.step || t("preparing")}</div>
          <div className="dep-progress-actions">
            {isPaused ? (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => void onResume(tool.id)}
              >
                <IconRefresh size={13} /> {t("Resume")}
              </button>
            ) : (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => void onPause(tool.id)}
              >
                <IconLoader size={13} /> {t("Pause")}
              </button>
            )}
            <button type="button" className="btn ghost small" onClick={() => void onCancel(tool.id)}>
              <IconX size={13} /> {t("Cancel")}
            </button>
          </div>
          {active.logs && active.logs.length > 0 && (
            <details className="dep-logs">
              <summary>{t("Installation log")}</summary>
              <pre>{active.logs.slice(-18).join("\n")}</pre>
            </details>
          )}
        </div>
      )}

      {isQueued && (
        <div className="dep-queued">
          <span className="dep-wait">
            <IconLoader size={14} /> {t("Queued to start…")}
          </span>
          <button type="button" className="btn ghost small" onClick={() => void onCancel(tool.id)}>
            <IconX size={13} /> {t("Remove from queue")}
          </button>
        </div>
      )}

      {activeFailed && (
        <div className="error-banner dep-error">
          <IconAlert size={15} /> {lastOp?.error || t("Installation failed.")}
          <button
            type="button"
            className="btn ghost small"
            onClick={() => requestInstall((lastOp?.parts || []).join(",") || "all")}
          >
            <IconRefresh size={13} /> {t("Try again")}
          </button>
        </div>
      )}

      {installable && tokenParts && (
        <div className="dep-token">
          <div className="dep-token-title">
            <IconInfo size={14} /> {t("External token required")}
          </div>
          <p>{tool.token_hint || t("Enter a token to download this model's weights.")}</p>
          {tool.token_url && (
            <a href={tool.token_url} target="_blank" rel="noreferrer">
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
            disabled={mirror}
          />
          {tool.allow_mirror && (
            <label className="dep-check">
              <input
                type="checkbox"
                checked={mirror}
                onChange={(event) => setMirror(event.target.checked)}
              />
              {t("Use public mirror without token")}
            </label>
          )}
          <div className="dep-token-actions">
            <button type="button" className="btn ghost small" onClick={() => setTokenParts(null)}>
              {t("Cancel")}
            </button>
            <button
              type="button"
              className="btn primary small"
              disabled={busy || (!token && !mirror)}
              onClick={confirmTokenInstall}
            >
              <IconDownload size={14} /> {t("Start download")}
            </button>
          </div>
        </div>
      )}

      {installable && !tokenParts && (
        <div className="dep-actions">
          {needsRuntime && needsModels && (
            <button
              type="button"
              className="btn primary small"
              disabled={busy || busyOther || isActive || isQueued}
              onClick={() => requestInstall("runtime,models")}
            >
              <IconDownload size={14} /> {t("Download all")}
            </button>
          )}
          {needsRuntime && (
            <button
              type="button"
              className={`btn ${needsModels ? "subtle" : "primary"} small`}
              disabled={busy || busyOther || isActive || isQueued}
              onClick={() => requestInstall("runtime")}
            >
              <IconDownload size={14} />{" "}
              {runtime?.status === "partial" ? t("Reinstall runtime") : t("Download runtime")}
            </button>
          )}
          {needsModels && (
            <button
              type="button"
              className={`btn ${needsRuntime ? "subtle" : "primary"} small`}
              disabled={busy || busyOther || isActive || isQueued}
              onClick={() => requestInstall("models")}
            >
              <IconDownload size={14} />{" "}
              {models?.status === "partial" ? t("Reinstall models") : t("Download models")}
            </button>
          )}
          {installedParts.length > 0 && tool.status !== "not-required" && (
            <button
              type="button"
              className="btn ghost small danger"
              disabled={busy || busyOther || isActive || isQueued}
              onClick={removeParts}
            >
              <IconTrash size={14} /> {t("Remove")}
            </button>
          )}
          {(busy || busyOther) && !isActive && !isQueued && (
            <span className="dep-wait">
              <IconLoader size={14} /> {t("Wait for the current operation…")}
            </span>
          )}
        </div>
      )}
    </article>
  );
}
