import { useEffect, useMemo, useRef, useState } from "react";
import { api, formatDuration, formatSize } from "../api/client";
import { LOCALES } from "../i18n";
import {
  settingsToolsTabForCategory,
  useWorkspace,
  type SettingsToolsTab,
} from "../state/store";
import { iconFor } from "./ToolRail";
import { PromptsSettings } from "./PromptsSettings";
import {
  Check,
  CircleAlert,
  CircleX,
  Download,
  Info,
  LoaderCircle,
  Pause,
  Play,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import type {
  DependencyOperation,
  DependencyPart,
  DependencyPartStatus,
  DependencyTool,
  HealthInfo,
  ToolConfig,
  ToolsConfig,
} from "../types";

const PART_LABEL: Record<string, string> = {
  runtime: "Runtime",
  models: "Models / data",
};

const PART_ORDER = ["runtime", "models"] as const;
type PartKey = (typeof PART_ORDER)[number];

const TOOLS_TABS: SettingsToolsTab[] = ["audio", "image", "3d", "animation", "other"];

const TOOLS_TAB_LABEL: Record<SettingsToolsTab, string> = {
  audio: "Audio",
  image: "Image",
  "3d": "3D",
  animation: "Animation",
  other: "Other",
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
  if (status === "installed" || status === "embedded") return <Check size={14} />;
  if (status === "partial") return <CircleAlert size={14} />;
  if (status === "missing") return <Download size={14} />;
  return <Info size={14} />;
}

function isInstalled(part: DependencyPart | undefined): boolean {
  return Boolean(part && (part.status === "installed" || part.status === "embedded"));
}

interface RequirementSource {
  id: string;
  label: string;
  description?: string;
  icon?: string;
  category: string;
  dependencies: DependencyTool[];
  utility?: boolean;
}

/** Invert ui_tools: every UI tool with its direct + transitive dependencies. */
function buildRequirementSources(
  config: ToolsConfig | null,
  dependencies: DependencyTool[],
  t: (key: string) => string
): RequirementSource[] {
  if (!config) return [];
  const byId = new Map(dependencies.map((dep) => [dep.id, dep]));
  const expand = (direct: DependencyTool[]): DependencyTool[] => {
    const result: DependencyTool[] = [];
    const seen = new Set<string>();
    const visit = (dep: DependencyTool) => {
      for (const required of dep.requires || []) {
        const child = byId.get(required);
        if (child) visit(child);
      }
      if (seen.has(dep.id)) return;
      seen.add(dep.id);
      result.push(dep);
    };
    direct.forEach(visit);
    return result;
  };
  const sources: RequirementSource[] = [];
  for (const tool of Object.values(config.tools || {}) as ToolConfig[]) {
    const direct = dependencies.filter((dep) => (dep.ui_tools || []).includes(tool.id));
    if (!direct.length) continue;
    sources.push({
      id: tool.id,
      label: tool.label,
      description: tool.description,
      icon: tool.ui?.icon,
      category: tool.category,
      dependencies: expand(direct),
    });
  }
  const localai = byId.get("localai");
  if (localai) {
    sources.push({
      id: "prompts",
      label: t("Prompt improvement and translation"),
      description: t(
        "Local AI runtime and the shared Qwen3-4B used to translate/improve prompts and to name jobs and assets."
      ),
      icon: "texture",
      category: "utility",
      dependencies: expand([localai]),
      utility: true,
    });
  }
  return sources;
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
    cancelOperation,
    pauseOperation,
    resumeOperation,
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

  const dependencyTools = useMemo(
    () => depsStatus?.tools || [],
    [depsStatus]
  );
  const requirementSources = useMemo(
    () => buildRequirementSources(config, dependencyTools, t),
    [config, dependencyTools, t]
  );
  const sharedUsage = useMemo(() => {
    const usage = new Map<string, number>();
    for (const source of requirementSources) {
      for (const dep of source.dependencies) {
        usage.set(dep.id, (usage.get(dep.id) || 0) + 1);
      }
    }
    return usage;
  }, [requirementSources]);
  const sourcesByTab = useMemo(() => {
    const groups: Record<SettingsToolsTab, RequirementSource[]> = {
      audio: [],
      image: [],
      "3d": [],
      animation: [],
      other: [],
    };
    for (const source of requirementSources) {
      groups[settingsToolsTabForCategory(source.category)].push(source);
    }
    return groups;
  }, [requirementSources]);
  const missingByTab = useMemo(() => {
    const counts: Record<SettingsToolsTab, number> = {
      audio: 0,
      image: 0,
      "3d": 0,
      animation: 0,
      other: 0,
    };
    for (const key of TOOLS_TABS) {
      const seen = new Set<string>();
      for (const source of sourcesByTab[key]) {
        for (const dep of source.dependencies) {
          if (seen.has(dep.id)) continue;
          seen.add(dep.id);
          if (dep.status === "missing" || dep.status === "partial") counts[key] += 1;
        }
      }
    }
    return counts;
  }, [sourcesByTab]);
  const activeSources =
    tab === "general" || tab === "prompts" ? [] : sourcesByTab[tab];

  if (!open) return null;

  const isAppImage = depsStatus?.mode === "appimage" || health?.mode === "appimage";
  const embedded = Boolean(depsStatus?.embedded ?? health?.embedded ?? isAppImage);
  const installable = Boolean(depsStatus?.installable ?? health?.installable ?? !embedded);
  const summary = depsStatus
    ? {
        total: depsStatus.tools.length,
        installed: depsStatus.tools.filter(
          (tool) => tool.status === "installed" || tool.status === "embedded"
        ).length,
        missing: depsStatus.tools.filter(
          (tool) => tool.status === "missing" || tool.status === "partial"
        ).length,
        active:
          (depsStatus.operations || []).length +
          (depsStatus.queue || []).length,
      }
    : health?.dependencies;
  const disk = health?.disk;
  const device = health?.device;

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

  const localai = depsStatus?.tools.find((item) => item.id === "localai");
  const qwen3 = depsStatus?.tools.find((item) => item.id === "qwen3");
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
            <X size={17} />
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
            aria-selected={tab === "prompts"}
            className={`settings-tab${tab === "prompts" ? " active" : ""}`}
            onClick={() => setTab("prompts")}
          >
            {t("AI prompts")}
          </button>
          {TOOLS_TABS.map((key) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              className={`settings-tab${tab === key ? " active" : ""}`}
              onClick={() => setTab(key)}
            >
              {t(TOOLS_TAB_LABEL[key])}
              {missingByTab[key] > 0 && (
                <span className="settings-tab-badge">{missingByTab[key]}</span>
              )}
            </button>
          ))}
        </div>

        <div className="settings-body">
          {tab === "general" ? (
            <section className="settings-section" aria-label={t("General details")}>
              <div className="settings-card">
                <h3>
                  <Info size={15} /> {t("Application")}
                </h3>
                <dl className="settings-kv">
                  <div>
                    <dt>{t("Catalog version")}</dt>
                    <dd>{config?.version || health?.version || "—"}</dd>
                  </div>
                  <div>
                    <dt>{t("Mode")}</dt>
                    <dd>{modeLabel(depsStatus?.mode || health?.mode, embedded, t)}</dd>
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
                    <dd className="mono">{health?.data_dir || depsStatus?.data_dir || "—"}</dd>
                  </div>
                  <div>
                    <dt>Runtimes</dt>
                    <dd className="mono">{health?.runtimes_dir || depsStatus?.runtimes_dir || "—"}</dd>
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
                      className={`btn small${locale === item.id ? " primary" : " subtle"}`}
                      aria-pressed={locale === item.id}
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
                      : t("Local AI runtime or Qwen3-4B not installed — download them in Settings → Other.")}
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
                  "All jobs (UI and CLI) are serialized — there are never two tools using the GPU at the same time. Downloads run in parallel in the background. Credits, models and licenses are in"
                )}{" "}
                <code>NOTICE.md</code>.
              </div>
            </section>
          ) : tab === "prompts" ? (
            <PromptsSettings />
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
                  onClick={() => void refreshDependencies()}
                  disabled={dependenciesLoading}
                >
                  <RefreshCw size={14} /> {t("Refresh")}
                </button>
              </div>

              {embedded && (
                <div className="settings-note">
                  {t(
                    "This AppImage already includes runtimes, weights and the animation catalog. Download actions are disabled."
                  )}
                </div>
              )}

              {dependenciesError && (
                <div className="error-banner">
                  <CircleAlert size={15} /> {dependenciesError}
                </div>
              )}

              {!depsStatus && dependenciesLoading && (
                <div className="settings-loading">
                  <span className="spinner" /> {t("Loading dependencies…")}
                </div>
              )}

              {depsStatus && activeSources.length > 0 && (
                <div className="dep-tool-grid">
                  {activeSources.map((source) => (
                    <ToolRequirementCard
                      key={source.id}
                      source={source}
                      operations={depsStatus.operations || []}
                      queue={depsStatus.queue || []}
                      history={depsStatus.history || []}
                      sharedUsage={sharedUsage}
                      installable={installable}
                      onInstall={installDependency}
                      onRemove={removeDependency}
                      onCancelOperation={cancelOperation}
                      onPauseOperation={pauseOperation}
                      onResumeOperation={resumeOperation}
                    />
                  ))}
                </div>
              )}

              {depsStatus && activeSources.length === 0 && (
                <p className="muted">
                  {requirementSources.length === 0
                    ? t("No dependency registered in this environment.")
                    : t("No dependency in this category.")}
                </p>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

interface ToolRequirementCardProps {
  source: RequirementSource;
  operations: DependencyOperation[];
  queue: DependencyOperation[];
  history: DependencyOperation[];
  sharedUsage: Map<string, number>;
  installable: boolean;
  onInstall: (
    id: string,
    opts?: { parts?: string | string[]; token?: string }
  ) => Promise<unknown>;
  onRemove: (id: string, parts?: string | string[]) => Promise<unknown>;
  onCancelOperation: (opId: string) => Promise<unknown>;
  onPauseOperation: (opId: string) => Promise<unknown>;
  onResumeOperation: (opId: string) => Promise<unknown>;
}

function ToolRequirementCard({
  source,
  operations,
  queue,
  history,
  sharedUsage,
  installable,
  onInstall,
  onRemove,
  onCancelOperation,
  onPauseOperation,
  onResumeOperation,
}: ToolRequirementCardProps) {
  const { t } = useWorkspace();
  const Icon = iconFor(source.id, source.icon);
  const rows = source.dependencies.flatMap((dep) =>
    PART_ORDER.filter((key) => {
      const part = dep.parts[key];
      return Boolean(part?.required);
    }).map((key) => ({ dep, partKey: key }))
  );
  const totalSize = rows.reduce(
    (total, row) => total + (row.dep.parts[row.partKey]?.size || 0),
    0
  );
  const installedSize = rows.reduce((total, row) => {
    const part = row.dep.parts[row.partKey];
    return total + (isInstalled(part) ? part?.size || 0 : 0);
  }, 0);
  const allInstalled =
    rows.length > 0 &&
    rows.every((row) => isInstalled(row.dep.parts[row.partKey]));

  return (
    <article className="dependency-card dep-tool-card">
      <div className="dep-top">
        <span className="dep-icon">
          <Icon size={18} />
        </span>
        <div className="dep-heading">
          <div className="dep-title-row">
            <h4>{source.label}</h4>
            {rows.length > 0 && (
              <span
                className={`dep-status ${allInstalled ? "ok" : "warn"}`}
                title={t("Installed size: {installed} of {total}", {
                  installed: formatSize(installedSize),
                  total: formatSize(totalSize),
                })}
              >
                {allInstalled ? (
                  <>
                    <Check size={14} /> {t("Installed")}
                  </>
                ) : (
                  <>
                    <Download size={14} />{" "}
                    {formatSize(Math.max(0, totalSize - installedSize))}
                  </>
                )}
              </span>
            )}
          </div>
          {source.description && <p className="dep-desc">{source.description}</p>}
        </div>
      </div>

      <div className="dep-downloads">
        {source.dependencies.map((dep) => {
          const depRows = rows.filter((row) => row.dep.id === dep.id);
          if (!depRows.length) return null;
          return (
            <div className="dep-download-group" key={dep.id}>
              <div className="dep-download-head">
                <span className="dep-download-title">{dep.label}</span>
                {sharedUsage.get(dep.id)! > 1 && (
                  <span className="dep-shared" title={t("Used by more than one tool")}>
                    {t("Shared")}
                  </span>
                )}
                {dep.model?.repo && (
                  <a
                    href={dep.model.repo}
                    target="_blank"
                    rel="noreferrer"
                    className="dep-download-source"
                  >
                    {dep.model.repo.replace(/^https?:\/\//, "")}
                  </a>
                )}
              </div>
              {depRows.map(({ partKey }) => (
                <RequirementRow
                  key={`${dep.id}:${partKey}`}
                  dep={dep}
                  partKey={partKey}
                  part={dep.parts[partKey]}
                  match={findOperation(operations, queue, dep.id, partKey)}
                  lastOperation={findLastOperation(history, dep.id, partKey)}
                  shared={sharedUsage.get(dep.id)! > 1}
                  installable={installable}
                  onInstall={onInstall}
                  onRemove={onRemove}
                  onCancelOperation={onCancelOperation}
                  onPauseOperation={onPauseOperation}
                  onResumeOperation={onResumeOperation}
                />
              ))}
            </div>
          );
        })}
      </div>
    </article>
  );
}

interface OperationMatch {
  op: DependencyOperation;
  active: boolean;
}

function opCovers(op: DependencyOperation, partKey: PartKey): boolean {
  return (op.parts || []).map(String).includes(partKey);
}

function findOperation(
  operations: DependencyOperation[],
  queue: DependencyOperation[],
  depId: string,
  partKey: PartKey
): OperationMatch | null {
  const active = operations.find((op) => op.tool === depId && opCovers(op, partKey));
  if (active) return { op: active, active: true };
  const queued = queue.find((op) => op.tool === depId && opCovers(op, partKey));
  return queued ? { op: queued, active: false } : null;
}

function findLastOperation(
  history: DependencyOperation[],
  depId: string,
  partKey: PartKey
): DependencyOperation | null {
  return history.find((op) => op.tool === depId && opCovers(op, partKey)) || null;
}

interface RequirementRowProps {
  dep: DependencyTool;
  partKey: PartKey;
  part?: DependencyPart;
  match: OperationMatch | null;
  lastOperation: DependencyOperation | null;
  shared: boolean;
  installable: boolean;
  onInstall: (
    id: string,
    opts?: { parts?: string | string[]; token?: string }
  ) => Promise<unknown>;
  onRemove: (id: string, parts?: string | string[]) => Promise<unknown>;
  onCancelOperation: (opId: string) => Promise<unknown>;
  onPauseOperation: (opId: string) => Promise<unknown>;
  onResumeOperation: (opId: string) => Promise<unknown>;
}

function RequirementRow({
  dep,
  partKey,
  part,
  match,
  lastOperation,
  shared,
  installable,
  onInstall,
  onRemove,
  onCancelOperation,
  onPauseOperation,
  onResumeOperation,
}: RequirementRowProps) {
  const { t, toast } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tokenOpen, setTokenOpen] = useState(false);
  const [token, setToken] = useState("");
  if (!part) return null;

  const installed = isInstalled(part);
  const embedded = part.status === "embedded";
  const operation = match?.op || null;
  const active = match?.active ? operation : null;
  const queued = match && !match.active ? operation : null;
  const paused = active?.status === "paused";
  const removing = active?.kind === "remove";
  const partLabel = part.label || t(PART_LABEL[partKey]);
  const needsToken = Boolean(
    dep.requires_token && dep.token_parts.includes(partKey) && !installed
  );
  const failed =
    !operation && lastOperation && lastOperation.status === "error"
      ? lastOperation
      : null;

  const message = (exc: unknown) =>
    exc instanceof Error ? exc.message : String(exc);

  const requestInstall = async (withToken?: string) => {
    if (busy) return;
    if (needsToken && !withToken && !tokenOpen) {
      setTokenOpen(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onInstall(dep.id, { parts: partKey, token: withToken });
      setTokenOpen(false);
      setToken("");
    } catch (exc) {
      const text = message(exc);
      setError(text);
      toast(text, "error");
    } finally {
      setBusy(false);
    }
  };

  const requestRemove = async () => {
    if (busy) return;
    const suffix = shared
      ? ` ${t("It may be shared with other tools.")}`
      : "";
    if (
      !window.confirm(
        t("Remove {tool} ({part})? The downloaded files will be deleted.", {
          tool: dep.label,
          part: partLabel,
        }) + suffix
      )
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onRemove(dep.id, partKey);
    } catch (exc) {
      const text = message(exc);
      setError(text);
      toast(text, "error");
    } finally {
      setBusy(false);
    }
  };

  const runOperation = async (action: () => Promise<unknown>) => {
    if (!operation) return;
    setError(null);
    try {
      await action();
    } catch (exc) {
      const text = message(exc);
      setError(text);
      toast(text, "error");
    }
  };

  return (
    <div className={`dep-req dep-req-${part.status}`}>
      <div className="dep-req-main">
        <span className={`dep-dot ${part.status}`} />
        <div className="dep-req-text">
          <span className="dep-req-name">
            {statusIcon(part.status)} {partLabel}
          </span>
          <span className="dep-req-meta">
            {formatSize(part.size || 0)} · {t(statusLabel(part.status))}
            {part.status === "partial" && part.missing?.length ? (
              <span className="dep-part-missing" title={part.missing.join("\n")}>
                {" "}
                · {t("{count} missing", { count: part.missing.length })}
              </span>
            ) : null}
          </span>
        </div>
        <div className="dep-req-actions">
          {installed ? (
            <>
              <span className="dep-installed-chip">
                <Check size={12} /> {embedded ? t("Bundled") : t("Installed")}
              </span>
              {installable && !embedded && (
                <button
                  type="button"
                  className="icon-btn danger"
                  title={t("Remove")}
                  aria-label={t("Remove {tool}", { tool: partLabel })}
                  disabled={busy || Boolean(operation)}
                  onClick={() => void requestRemove()}
                >
                  <Trash2 size={14} />
                </button>
              )}
            </>
          ) : operation ? (
            <>
              {active && !removing && (
                <button
                  type="button"
                  className="btn ghost small"
                  onClick={() =>
                    void runOperation(() =>
                      paused
                        ? onResumeOperation(active.id)
                        : onPauseOperation(active.id)
                    )
                  }
                >
                  {paused ? <Play size={13} /> : <Pause size={13} />}{" "}
                  {paused ? t("Resume") : t("Pause")}
                </button>
              )}
              <button
                type="button"
                className="btn ghost small"
                onClick={() => void runOperation(() => onCancelOperation(operation.id))}
              >
                <CircleX size={13} /> {t("Cancel")}
              </button>
            </>
          ) : installable ? (
            <button
              type="button"
              className="btn primary small"
              disabled={busy}
              onClick={() => void requestInstall()}
            >
              <Download size={14} />{" "}
              {part.status === "partial" ? t("Reinstall") : t("Download")}
            </button>
          ) : (
            <span className="dep-req-meta">{t(statusLabel(part.status))}</span>
          )}
        </div>
      </div>

      {active && !removing && (
        <div className="dep-progress" aria-live="polite">
          <div className="dep-progress-head">
            <span>{paused ? t("Paused…") : t("Downloading…")}</span>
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
          {active.logs && active.logs.length > 0 && (
            <details className="dep-logs">
              <summary>{t("Installation log")}</summary>
              <pre>{active.logs.slice(-18).join("\n")}</pre>
            </details>
          )}
        </div>
      )}

      {active && removing && (
        <div className="dep-queued">
          <span className="dep-wait">
            <LoaderCircle size={14} /> {t("Removing…")}
          </span>
        </div>
      )}

      {queued && (
        <div className="dep-queued">
          <span className="dep-wait">
            <LoaderCircle size={14} />{" "}
            {queued.status === "paused" ? t("Paused") : t("In queue")}
          </span>
          {queued.status === "paused" && (
            <button
              type="button"
              className="btn ghost small"
              onClick={() => void runOperation(() => onResumeOperation(queued.id))}
            >
              <Play size={13} /> {t("Resume")}
            </button>
          )}
        </div>
      )}

      {(error || failed) && (
        <div className="error-banner dep-error">
          <CircleAlert size={15} /> {error || failed?.error || t("Installation failed.")}
          {failed && !error && (
            <button
              type="button"
              className="btn ghost small"
              onClick={() => void requestInstall()}
            >
              <RefreshCw size={13} /> {t("Try again")}
            </button>
          )}
        </div>
      )}

      {tokenOpen && needsToken && (
        <div className="dep-token">
          <div className="dep-token-title">
            <Info size={14} /> {t("External token required")}
          </div>
          <p>{dep.token_hint || t("Enter a token to download this model's weights.")}</p>
          {dep.token_url && (
            <a href={dep.token_url} target="_blank" rel="noreferrer">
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
          <div className="dep-token-actions">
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
              onClick={() => void requestInstall(token)}
            >
              <Download size={14} /> {t("Start download")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
