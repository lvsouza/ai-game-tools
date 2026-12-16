import { useEffect, useMemo, useRef, useState } from "react";
import { api, formatSize } from "../api/client";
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

function modeLabel(mode?: string): string {
  if (mode === "appimage") return "AppImage (offline)";
  if (mode === "container") return "Container (downloads sob demanda)";
  return "—";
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
                    <dd>{modeLabel(deps.status?.mode || health?.mode)}</dd>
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
                {!isAppImage && (
                  <p className="settings-hint">
                    {namingInstalled
                      ? "Pacote Nomeador local instalado."
                      : "Pacote Nomeador local não instalado — baixe em Configurações → Ferramentas."}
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
                    <dt>GPU / ROCm</dt>
                    <dd className={device?.gpu ? "ok" : "warn"}>
                      {device?.gpu ? "disponível" : "não detectada"}
                    </dd>
                  </div>
                  <div>
                    <dt>/dev/kfd</dt>
                    <dd className="mono">{device?.kfd ? "ok" : "ausente"}</dd>
                  </div>
                  <div>
                    <dt>/dev/dri</dt>
                    <dd className="mono">{device?.dri ? "ok" : "ausente"}</dd>
                  </div>
                  <div>
                    <dt>Arquitetura ROCm</dt>
                    <dd className="mono">{device?.gpu_arch || "gfx1102"}</dd>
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
                    terceiros é embutido no container.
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

              {isAppImage && (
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

              {deps.status?.tools.map((tool) => (
                <DependencyCard
                  key={tool.id}
                  tool={tool}
                  active={deps.status?.active || null}
                  appimage={Boolean(isAppImage)}
                  uiToolLabels={uiToolLabels}
                  onInstall={(id, parts, token, mirror) =>
                    run(deps.install(id, { parts, token, mirror }), "Download iniciado.")
                  }
                  onRemove={(id, parts) =>
                    run(deps.remove(id, parts), "Remoção iniciada.")
                  }
                  onCancel={(id) => run(deps.cancel(id), "Cancelamento solicitado.")}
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

interface DependencyCardProps {
  tool: DependencyTool;
  active: DependencyOperation | null;
  appimage: boolean;
  uiToolLabels: Record<string, string>;
  onInstall: (id: string, parts: string, token?: string, mirror?: boolean) => Promise<void>;
  onRemove: (id: string, parts: string) => Promise<void>;
  onCancel: (id: string) => Promise<void>;
}

function DependencyCard({
  tool,
  active,
  appimage,
  uiToolLabels,
  onInstall,
  onRemove,
  onCancel,
}: DependencyCardProps) {
  const [tokenParts, setTokenParts] = useState<string | null>(null);
  const [token, setToken] = useState("");
  const [mirror, setMirror] = useState(false);
  const [busy, setBusy] = useState(false);
  const Icon = iconFor(tool.id, tool.icon);
  const runtime = tool.parts.runtime;
  const models = tool.parts.models;
  const busyOther = Boolean(
    active && active.tool !== tool.id && ["queued", "running"].includes(active.status)
  );
  const isActive = Boolean(
    active && active.tool === tool.id && ["queued", "running"].includes(active.status)
  );
  const activeFailed = Boolean(active && active.tool === tool.id && active.status === "error");
  const allInstalled =
    (!runtime?.required || ["installed", "embedded"].includes(runtime.status)) &&
    (!models?.required || ["installed", "embedded"].includes(models.status));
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
    if (busy || busyOther || isActive) return;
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

  const removeParts = () => {
    if (busy || busyOther || isActive) return;
    const parts = [runtime?.required ? "runtime" : null, models?.required ? "models" : null]
      .filter(Boolean)
      .join(",");
    if (!parts) return;
    if (!window.confirm(`Remover ${tool.label} (${parts})? Os arquivos baixados serão apagados.`)) {
      return;
    }
    setBusy(true);
    void onRemove(tool.id, parts).finally(() => setBusy(false));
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
              tool.status === "installed" || tool.status === "embedded" ? "ok" :
              tool.status === "partial" ? "warn" : "missing"
            }`}>
              {statusIcon(tool.status)} {statusLabel(tool.status)}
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

      {isActive && (
        <div className="dep-progress">
          <div className="dep-progress-head">
            <span>{active?.kind === "remove" ? "Removendo" : "Baixando"}…</span>
            <span>{Math.round(active?.progress || 0)}%</span>
          </div>
          <div className="dep-progress-bar">
            <span style={{ width: `${Math.max(4, active?.progress || 0)}%` }} />
          </div>
          <div className="dep-progress-step">{active?.step || "preparando"}</div>
          <div className="dep-progress-actions">
            <button type="button" className="btn ghost small" onClick={() => void onCancel(tool.id)}>
              <IconX size={13} /> Cancelar
            </button>
          </div>
          {active?.logs && active.logs.length > 0 && (
            <details className="dep-logs">
              <summary>Log da instalação</summary>
              <pre>{active.logs.slice(-18).join("\n")}</pre>
            </details>
          )}
        </div>
      )}

      {activeFailed && (
        <div className="error-banner dep-error">
          <IconAlert size={15} /> {active?.error || "Falha na instalação."}
        </div>
      )}

      {!appimage && tokenParts && (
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

      {!appimage && !tokenParts && (
        <div className="dep-actions">
          {needsRuntime && needsModels && (
            <button
              type="button"
              className="btn primary small"
              disabled={busy || busyOther || isActive}
              onClick={() => requestInstall("runtime,models")}
            >
              <IconDownload size={14} /> Baixar tudo
            </button>
          )}
          {needsRuntime && (
            <button
              type="button"
              className={`btn ${needsModels ? "subtle" : "primary"} small`}
              disabled={busy || busyOther || isActive}
              onClick={() => requestInstall("runtime")}
            >
              <IconDownload size={14} /> {runtime?.status === "partial" ? "Reinstalar runtime" : "Baixar runtime"}
            </button>
          )}
          {needsModels && (
            <button
              type="button"
              className={`btn ${needsRuntime ? "subtle" : "primary"} small`}
              disabled={busy || busyOther || isActive}
              onClick={() => requestInstall("models")}
            >
              <IconDownload size={14} /> {models?.status === "partial" ? "Reinstalar modelos" : "Baixar modelos"}
            </button>
          )}
          {allInstalled && tool.status !== "not-required" && (
            <button
              type="button"
              className="btn ghost small danger"
              disabled={busy || busyOther || isActive}
              onClick={removeParts}
            >
              <IconTrash size={14} /> Remover
            </button>
          )}
          {(busy || busyOther) && !isActive && (
            <span className="dep-wait">
              <IconLoader size={14} /> Aguarde a operação atual…
            </span>
          )}
        </div>
      )}
    </article>
  );
}
