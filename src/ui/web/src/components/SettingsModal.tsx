import { useEffect, useMemo, useRef, useState } from "react";
import { api, formatDuration, formatSize } from "../api/client";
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
  models: "Modelos / dados",
};

function modeLabel(mode?: string, embedded?: boolean): string {
  if (mode === "appimage") {
    return embedded ? "AppImage (offline)" : "AppImage (downloads sob demanda)";
  }
  if (mode === "container") return "Container (downloads sob demanda)";
  return "—";
}

function formatSpeed(value?: number): string {
  if (!value || value <= 0) return "";
  return `${formatSize(Math.round(value))}/s`;
}

function statusLabel(status: DependencyPartStatus | string): string {
  switch (status) {
    case "installed":
      return "Instalado";
    case "embedded":
      return "Incluído";
    case "partial":
      return "Parcial";
    case "missing":
      return "Não instalado";
    case "not-required":
      return "Não necessário";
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
          ? "Nomeação automática de jobs e assets ativada."
          : "Nomeação automática desativada.",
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
  const namingInstalled = Boolean(
    localai && (localai.status === "installed" || localai.status === "embedded")
  );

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
              Configurações
            </h2>
            <p className="settings-subtitle">
              Detalhes gerais e dependências externas executadas localmente.
            </p>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="icon-btn"
            onClick={onClose}
            title="Fechar (Esc)"
            aria-label="Fechar configurações"
          >
            <IconX size={17} />
          </button>
        </header>

        <div className="settings-tabs" role="tablist" aria-label="Seções de configuração">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "general"}
            className={`settings-tab${tab === "general" ? " active" : ""}`}
            onClick={() => setTab("general")}
          >
            Geral
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "tools"}
            className={`settings-tab${tab === "tools" ? " active" : ""}`}
            onClick={() => setTab("tools")}
          >
            Ferramentas
            {summary && summary.missing > 0 && (
              <span className="settings-tab-badge">{summary.missing}</span>
            )}
          </button>
        </div>

        <div className="settings-body">
          {tab === "general" ? (
            <section className="settings-section" aria-label="Detalhes gerais">
              <div className="settings-card">
                <h3>
                  <IconInfo size={15} /> Aplicação
                </h3>
                <dl className="settings-kv">
                  <div>
                    <dt>Versão do catálogo</dt>
                    <dd>{config?.version || health?.version || "—"}</dd>
                  </div>
                  <div>
                    <dt>Modo</dt>
                    <dd>{modeLabel(deps.status?.mode || health?.mode, embedded)}</dd>
                  </div>
                  <div>
                    <dt>Servidor</dt>
                    <dd className={health?.ok ? "ok" : "err"}>
                      {health?.ok ? "online" : healthError ? "indisponível" : "verificando…"}
                    </dd>
                  </div>
                  <div>
                    <dt>Endpoint</dt>
                    <dd className="mono">{window.location.origin}</dd>
                  </div>
                  <div>
                    <dt>Ferramentas no catálogo</dt>
                    <dd>{health?.tools_count ?? (config ? Object.keys(config.tools).length : "—")}</dd>
                  </div>
                </dl>
              </div>

              <div className="settings-card">
                <h3>Workspace e dados</h3>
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
                    <dt>Saídas</dt>
                    <dd className="mono">{health?.outputs_dir || config?.outputs_dir || "—"}</dd>
                  </div>
                  <div>
                    <dt>Estado</dt>
                    <dd className="mono">{health?.data_dir || deps.status?.data_dir || "—"}</dd>
                  </div>
                  <div>
                    <dt>Runtimes</dt>
                    <dd className="mono">{health?.runtimes_dir || deps.status?.runtimes_dir || "—"}</dd>
                  </div>
                </dl>
              </div>

              <div className="settings-card">
                <h3>Nomeação de jobs e assets</h3>
                <label className="settings-toggle">
                  <input
                    type="checkbox"
                    checked={namingAuto}
                    disabled={namingBusy}
                    onChange={(event) => void toggleNaming(event.target.checked)}
                  />
                  <span>
                    <b>Nomear automaticamente com IA local</b>
                    <span className="muted">
                      Após gerar o asset, usa o Bonsai 2 2B local para criar nomes em inglês
                      (snake_case) para o job e para cada asset. Desligado ou sem o pacote, os
                      nomes seguem o comportamento atual.
                    </span>
                  </span>
                </label>
                {installable && (
                  <p className="settings-hint">
                    {namingInstalled
                      ? "Pacote IA local instalado."
                      : "Pacote IA local não instalado — baixe em Configurações → Ferramentas."}
                  </p>
                )}
              </div>

              <div className="settings-card">
                <h3>Armazenamento</h3>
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
                        <dt>Livre</dt>
                        <dd className="ok">{formatSize(disk.free)}</dd>
                      </div>
                      <div>
                        <dt>Em uso</dt>
                        <dd>
                          {formatSize(disk.used)} / {formatSize(disk.total)}
                        </dd>
                      </div>
                      <div>
                        <dt>Dependências instaladas</dt>
                        <dd>
                          {summary ? `${summary.installed}/${summary.total}` : "—"}
                        </dd>
                      </div>
                    </dl>
                  </>
                ) : (
                  <p className="muted">Informação de disco indisponível.</p>
                )}
              </div>

              <div className="settings-card">
                <h3>Dispositivo</h3>
                <dl className="settings-kv">
                  <div>
                    <dt>GPU</dt>
                    <dd className={device?.gpu ? "ok" : "warn"}>
                      {device?.gpu
                        ? `disponível (${device.vendor === "nvidia" ? "NVIDIA/CUDA" : device.vendor === "amd" ? "AMD/ROCm" : "GPU"})`
                        : "não detectada"}
                    </dd>
                  </div>
                  <div>
                    <dt>/dev/kfd (AMD)</dt>
                    <dd className="mono">{device?.kfd ? "ok" : "ausente"}</dd>
                  </div>
                  <div>
                    <dt>/dev/dri</dt>
                    <dd className="mono">{device?.dri ? "ok" : "ausente"}</dd>
                  </div>
                  <div>
                    <dt>/dev/nvidiactl</dt>
                    <dd className="mono">{device?.nvidia ? "ok" : "ausente"}</dd>
                  </div>
                  <div>
                    <dt>Arquitetura GPU</dt>
                    <dd className="mono">{device?.arch || device?.gpu_arch || "—"}</dd>
                  </div>
                </dl>
              </div>

              <div className="settings-note">
                <b>Fila única.</b> Todos os jobs (UI e CLI) são serializados — nunca há duas
                ferramentas usando a GPU ao mesmo tempo. Créditos, modelos e licenças estão em{" "}
                <code>NOTICE.md</code>.
              </div>
            </section>
          ) : (
            <section className="settings-section" aria-label="Dependências das ferramentas">
              <div className="settings-tools-head">
                <div>
                  <h3>Dependências externas</h3>
                  <p className="muted">
                    Baixe somente o runtime e os pesos da ferramenta que for usar. Nada de
                    terceiros é embutido nesta instalação.
                  </p>
                </div>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => void deps.refresh()}
                  disabled={deps.loading}
                >
                  <IconRefresh size={14} /> Atualizar
                </button>
              </div>

              {embedded && (
                <div className="settings-note">
                  Este AppImage já inclui runtimes, pesos e o catálogo de animações. As ações
                  de download ficam desabilitadas.
                </div>
              )}

              {deps.error && (
                <div className="error-banner">
                  <IconAlert size={15} /> {deps.error}
                </div>
              )}

              {!deps.status && deps.loading && (
                <div className="settings-loading">
                  <span className="spinner" /> Carregando dependências…
                </div>
              )}

              {deps.status && (
                <DownloadManager
                  active={deps.status.active}
                  queue={deps.status.queue || []}
                  labels={Object.fromEntries(
                    (deps.status.tools || []).map((item) => [item.id, item.label])
                  )}
                  onPause={(id) => run(deps.pause(id), "Download pausado.")}
                  onResume={(id) => run(deps.resume(id), "Download retomado.")}
                  onCancel={(id) => run(deps.cancel(id), "Cancelamento solicitado.")}
                  onCancelQueued={(opId) =>
                    run(deps.cancelOperation(opId), "Operação removida da fila.")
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
                    run(deps.install(id, { parts, token, mirror }), "Download iniciado.")
                  }
                  onRemove={(id, parts) =>
                    run(deps.remove(id, parts), "Remoção iniciada.")
                  }
                  onCancel={(id) => run(deps.cancel(id), "Cancelamento solicitado.")}
                  onPause={(id) => run(deps.pause(id), "Download pausado.")}
                  onResume={(id) => run(deps.resume(id), "Download retomado.")}
                />
              ))}

              {deps.status && deps.status.tools.length === 0 && (
                <p className="muted">Nenhuma dependência cadastrada neste ambiente.</p>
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
  if (!active && queue.length === 0) return null;
  const label = (id: string) => labels[id] || id;
  const paused = active?.status === "paused";
  return (
    <div className="dep-manager" aria-label="Gerenciador de downloads">
      {active && (
        <div className="dep-manager-active" aria-live="polite">
          <div className="dep-manager-top">
            <span className="dep-manager-title">
              <IconLoader size={14} />{" "}
              {active.kind === "remove" ? "Removendo" : paused ? "Pausado" : "Baixando"}{" "}
              {label(active.tool)}
            </span>
            <span className="dep-manager-pct">{Math.round(active.progress || 0)}%</span>
          </div>
          <div className="dep-progress-bar">
            <span style={{ width: `${Math.max(4, active.progress || 0)}%` }} />
          </div>
          <div className="dep-manager-meta">
            <span>{active.step || "preparando"}</span>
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
                <IconRefresh size={13} /> Retomar
              </button>
            ) : (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => onPause(active.tool)}
              >
                <IconLoader size={13} /> Pausar
              </button>
            )}
            <button type="button" className="btn ghost small" onClick={() => onCancel(active.tool)}>
              <IconX size={13} /> Cancelar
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
                {op.kind === "remove" ? "remoção" : "download"}
              </span>
              <button
                type="button"
                className="btn ghost small"
                onClick={() => onCancelQueued(op.id)}
              >
                <IconX size={13} /> Remover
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
    if (!window.confirm(`Remover ${tool.label} (${parts})? Os arquivos baixados serão apagados.`)) {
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
                isPaused ? "Pausado" : "Baixando"
              ) : isQueued ? (
                "Na fila"
              ) : (
                <>
                  {statusIcon(tool.status)} {statusLabel(tool.status)}
                </>
              )}
            </span>
          </div>
          <p className="dep-desc">{tool.description}</p>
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
            <span>Modelo</span>
            <b>{tool.model.name}</b>
          </div>
        )}
        {tool.model?.license && (
          <div>
            <span>Licença</span>
            <b>{tool.model.license}</b>
          </div>
        )}
        {tool.model?.repo && (
          <div>
            <span>Origem</span>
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
              <span className="dep-part-label">{part.label || PART_LABEL[key]}</span>
              <span className="dep-part-size">{formatSize(part.size || 0)}</span>
              <span className="dep-part-state">{statusLabel(part.status)}</span>
              {part.status === "partial" && part.missing?.length ? (
                <span className="dep-part-missing" title={part.missing.join("\n")}>
                  faltam {part.missing.length}
                </span>
              ) : null}
            </div>
          );
        })}
        {tool.total_size > 0 && (
          <div className="dep-total">
            Total do pacote: <b>{formatSize(tool.total_size)}</b>
          </div>
        )}
      </div>

      {isActive && active && (
        <div className="dep-progress" aria-live="polite">
          <div className="dep-progress-head">
            <span>
              {active.kind === "remove" ? "Removendo" : isPaused ? "Pausado" : "Baixando"}…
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
          <div className="dep-progress-step">{active.step || "preparando"}</div>
          <div className="dep-progress-actions">
            {isPaused ? (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => void onResume(tool.id)}
              >
                <IconRefresh size={13} /> Retomar
              </button>
            ) : (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => void onPause(tool.id)}
              >
                <IconLoader size={13} /> Pausar
              </button>
            )}
            <button type="button" className="btn ghost small" onClick={() => void onCancel(tool.id)}>
              <IconX size={13} /> Cancelar
            </button>
          </div>
          {active.logs && active.logs.length > 0 && (
            <details className="dep-logs">
              <summary>Log da instalação</summary>
              <pre>{active.logs.slice(-18).join("\n")}</pre>
            </details>
          )}
        </div>
      )}

      {isQueued && (
        <div className="dep-queued">
          <span className="dep-wait">
            <IconLoader size={14} /> Na fila para iniciar…
          </span>
          <button type="button" className="btn ghost small" onClick={() => void onCancel(tool.id)}>
            <IconX size={13} /> Remover da fila
          </button>
        </div>
      )}

      {activeFailed && (
        <div className="error-banner dep-error">
          <IconAlert size={15} /> {lastOp?.error || "Falha na instalação."}
          <button
            type="button"
            className="btn ghost small"
            onClick={() => requestInstall((lastOp?.parts || []).join(",") || "all")}
          >
            <IconRefresh size={13} /> Tentar novamente
          </button>
        </div>
      )}

      {installable && tokenParts && (
        <div className="dep-token">
          <div className="dep-token-title">
            <IconInfo size={14} /> Token externo necessário
          </div>
          <p>{tool.token_hint || "Informe um token para baixar os pesos deste modelo."}</p>
          {tool.token_url && (
            <a href={tool.token_url} target="_blank" rel="noreferrer">
              Abrir página do modelo / aceitar licença
            </a>
          )}
          <input
            type="password"
            autoComplete="off"
            spellCheck={false}
            placeholder="hf_… (não é salvo)"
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
              Usar espelho público sem token
            </label>
          )}
          <div className="dep-token-actions">
            <button type="button" className="btn ghost small" onClick={() => setTokenParts(null)}>
              Cancelar
            </button>
            <button
              type="button"
              className="btn primary small"
              disabled={busy || (!token && !mirror)}
              onClick={confirmTokenInstall}
            >
              <IconDownload size={14} /> Iniciar download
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
              <IconDownload size={14} /> Baixar tudo
            </button>
          )}
          {needsRuntime && (
            <button
              type="button"
              className={`btn ${needsModels ? "subtle" : "primary"} small`}
              disabled={busy || busyOther || isActive || isQueued}
              onClick={() => requestInstall("runtime")}
            >
              <IconDownload size={14} /> {runtime?.status === "partial" ? "Reinstalar runtime" : "Baixar runtime"}
            </button>
          )}
          {needsModels && (
            <button
              type="button"
              className={`btn ${needsRuntime ? "subtle" : "primary"} small`}
              disabled={busy || busyOther || isActive || isQueued}
              onClick={() => requestInstall("models")}
            >
              <IconDownload size={14} /> {models?.status === "partial" ? "Reinstalar modelos" : "Baixar modelos"}
            </button>
          )}
          {installedParts.length > 0 && tool.status !== "not-required" && (
            <button
              type="button"
              className="btn ghost small danger"
              disabled={busy || busyOther || isActive || isQueued}
              onClick={removeParts}
            >
              <IconTrash size={14} /> Remover
            </button>
          )}
          {(busy || busyOther) && !isActive && !isQueued && (
            <span className="dep-wait">
              <IconLoader size={14} /> Aguarde a operação atual…
            </span>
          )}
        </div>
      )}
    </article>
  );
}
