import { useEffect, useMemo, useState } from "react";
import { api, formatDateTime } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import { statusLabel, categoryAccent, jobTitle, visibleArtifacts } from "../tools/shared";
import { JobStatusBadge } from "./JobStatusBadge";
import { ArtifactThumb } from "./AssetThumb";
import {
  IconMenu,
  IconSettings,
  IconHistory,
  IconX,
  IconFile,
  IconDownload,
  IconAssets,
  IconRefresh,
} from "./icons";
import { isTerminal, type JobSummary } from "../types";
import { TypeSwitch } from "./TypeSwitch";

/** Top bar: brand, workspace, fila+histórico (popover único), assets, settings. */
export function Topbar() {
  const {
    jobs,
    selectedJobId,
    setHistoryOpen,
    historyOpen,
    config,
    configOpen,
    toggleConfig,
    assetsOpen,
    toggleAssets,
    settingsOpen,
    openSettings,
  } = useWorkspace();
  const [health, setHealth] = useState<{
    ok: boolean;
    time: string;
    workspace?: string;
    uploads_dir?: string;
    outputs_dir?: string;
  } | null>(null);

  const selectedJobName = useMemo(() => {
    const job = selectedJobId ? jobs.find((item) => item.id === selectedJobId) : null;
    return job ? jobTitle(job) : null;
  }, [jobs, selectedJobId]);

  const running = useMemo(() => jobs.filter((job) => job.status === "running"), [jobs]);
  const queued = useMemo(
    () => jobs.filter((job) => !isTerminal(job.status) && job.status !== "running"),
    [jobs]
  );
  const activeCount = running.length + queued.length;

  // Workspace real para o rótulo da barra superior.
  useEffect(() => {
    let alive = true;
    api
      .getHealth()
      .then((data) => {
        if (alive) setHealth(data);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!historyOpen) return;
    const onMouseDown = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest(".queue-popover") || target?.closest("[data-history-toggle]")) {
        return;
      }
      setHistoryOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setHistoryOpen(false);
    };
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [historyOpen, setHistoryOpen]);

  return (
    <>
      <header className="topbar">
      <div className="topbar-left">
        <button
          type="button"
          className={`btn ghost icon hamburger${configOpen ? " open" : ""}`}
          title={configOpen ? "Recolher painel de criação" : "Abrir painel de criação"}
          aria-expanded={configOpen}
          onClick={toggleConfig}
        >
          <IconMenu size={18} />
        </button>

        <div className="brand">
          <span className="brand-mark">AI</span>
          <div>
            <span className="brand-name">AIGameTools</span>
            <span
              className="brand-ws"
              title={selectedJobName || health?.workspace || config?.workspace || ""}
            >
              {workspaceLabel(health?.workspace || config?.workspace, selectedJobName)}
            </span>
          </div>
        </div>
      </div>

      <TypeSwitch />

      <div className="topbar-actions">
        <button
          type="button"
          className={`topbar-btn${running.length > 0 ? " running" : ""}${historyOpen ? " open" : ""}`}
          onClick={() => setHistoryOpen(!historyOpen)}
          title="Fila e histórico de jobs"
          data-history-toggle
        >
          {running.length > 0 && <span className="live-dot" />}
          <IconHistory size={16} />
          {activeCount > 0 && <span className="count">{activeCount}</span>}
        </button>

        <button
          type="button"
          className={`topbar-btn${settingsOpen ? " open" : ""}`}
          onClick={() => openSettings("general")}
          title="Configurações"
        >
          <IconSettings size={16} />
        </button>

        <button
          type="button"
          className={`topbar-btn${assetsOpen ? " open" : ""}`}
          onClick={toggleAssets}
          title={assetsOpen ? "Recolher assets" : "Mostrar assets"}
          aria-expanded={assetsOpen}
        >
          <IconAssets size={16} />
        </button>
      </div>

      {historyOpen && <HistoryPopover />}
      </header>

    </>
  );
}

const HISTORY_PAGE = 10;

/**
 * Popover único: grupo "Fila" (só quando há jobs ativos) e grupo "Histórico"
 * paginado no server (10 por página + "Ver mais").
 */
export function HistoryPopover() {
  const { jobs, selectJob, refreshJobs, toast, setHistoryOpen } = useWorkspace();
  const running = jobs.filter((job) => job.status === "running");
  const queued = jobs.filter((job) => !isTerminal(job.status) && job.status !== "running");

  const [history, setHistory] = useState<JobSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loaded, setLoaded] = useState(0);
  const [loading, setLoading] = useState(false);

  const loadPage = async (offset: number) => {
    setLoading(true);
    try {
      const page = await api.listJobsPage(HISTORY_PAGE, offset);
      setHistory((current) => (offset === 0 ? page.jobs : [...current, ...page.jobs]));
      setTotal(page.total);
      setLoaded(offset === 0 ? page.jobs.length : offset + page.jobs.length);
    } catch (error) {
      toast(
        `Falha ao carregar histórico: ${error instanceof Error ? error.message : error}`,
        "error"
      );
    } finally {
      setLoading(false);
    }
  };

  // Recarrega a primeira página quando o popover abre.
  useEffect(() => {
    void loadPage(0);
    void refreshJobs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cancel = async (event: React.MouseEvent, job: JobSummary) => {
    event.stopPropagation();
    try {
      await api.cancelJob(job.id);
      toast("Cancelamento solicitado.", "info");
      void refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  };

  const hasMore = loaded < total;

  return (
    <div className="popover queue-popover">
      <div className="queue-head">
        <span>Fila e histórico</span>
        <div style={{ display: 'flex' }}>
          <button
            type="button"
            className="icon-btn"
            title="Atualizar"
            onClick={() => {
              void loadPage(0);
              void refreshJobs();
            }}
          >
            <IconRefresh size={15} />
          </button>
          <button type="button" className="icon-btn" onClick={() => setHistoryOpen(false)}>
            <IconX size={15} />
          </button>
        </div>
      </div>
      <div className="queue-body">
        {running.length === 0 && queued.length === 0 && history.length === 0 && !loading && (
          <div className="queue-empty">Nenhum job ainda.</div>
        )}

        {running.length + queued.length > 0 && (
          <>
            <div className="queue-section">Fila</div>
            {running.map((job) => (
              <QueueRow key={job.id} job={job} onSelect={selectJob} onCancel={cancel} />
            ))}
            {queued.map((job) => (
              <QueueRow key={job.id} job={job} onSelect={selectJob} onCancel={cancel} />
            ))}
          </>
        )}

        <div className="queue-section">Histórico</div>
        {history.map((job) => (
          <QueueRow
            key={job.id}
            job={job}
            onSelect={(jobId) => {
              // histórico: restaura o formulário do asset e trava os campos
              selectJob(jobId, { switchTool: false });
            }}
          />
        ))}
        {loading && (
          <div className="queue-empty">
            <span className="spinner" /> Carregando…
          </div>
        )}
        {!loading && history.length === 0 && running.length + queued.length === 0 && (
          <div className="queue-empty">Nenhum trabalho concluído ainda.</div>
        )}
        {!loading && history.length > 0 && (
          <div className="queue-more">
            <span className="muted">
              {loaded}/{total} concluídos
            </span>
            {hasMore && (
              <button type="button" className="btn subtle small" onClick={() => void loadPage(loaded)}>
                Ver mais
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

interface QueueRowProps {
  job: JobSummary;
  onSelect: (jobId: string, opts?: { switchTool?: boolean }) => void;
  onCancel?: (event: React.MouseEvent, job: JobSummary) => void;
}

function QueueRow({ job, onSelect, onCancel }: QueueRowProps) {
  const tool = useTool(job.tool);
  const artifacts = visibleArtifacts(job);
  const artifact = artifacts.find((item) => item.primary) || artifacts[0];
  const cancellable = !isTerminal(job.status);

  return (
    <div
      className="queue-item"
      onClick={() => onSelect(job.id, { switchTool: true })}
      role="button"
      tabIndex={0}
    >
      <span className="qi-icon" style={{ color: categoryAccent(tool?.category || "") }}>
        {artifact ? (
          <ArtifactThumb artifact={artifact} thumbnailUrl={job.thumbnail_url} iconSize={16} />
        ) : (
          <IconFile size={16} />
        )}
      </span>
      <div className="qi-main">
        <div className="qi-title">{jobTitle({ title: job.title, label: job.label, tool: job.tool })}</div>
        <div className="qi-sub">
          {statusLabel(job)} · {formatDateTime(job.created)}
          {job.error ? ` · ${job.error}` : ""}
        </div>
      </div>
      <JobStatusBadge status={job.status} queuePosition={job.queue_position} />
      {cancellable && onCancel && (
        <button
          type="button"
          className="icon-btn"
          title="Cancelar job"
          aria-label={`Cancelar job ${job.tool}`}
          onClick={(event) => onCancel(event, job)}
        >
          <IconX size={14} />
        </button>
      )}
      {artifact && isTerminal(job.status) && (
        <a
          className="icon-btn"
          title={`Baixar ${artifact.name}`}
          href={`${artifact.url}?download=1`}
          onClick={(event) => event.stopPropagation()}
        >
          <IconDownload size={14} />
        </a>
      )}
    </div>
  );
}

/** Compact workspace label for the topbar (folder name + "…"). */
function workspaceLabel(path?: string | null, jobName?: string | null): string {
  if (jobName) return `workspace · ${jobName}`;
  if (!path) return "geração local";
  const parts = path.split("/").filter(Boolean);
  const name = parts[parts.length - 1];
  if (!name || name === "/") return "geração local";
  return `workspace · ${name}`;
}
