import { useEffect, useMemo, useRef, useState } from "react";
import { api, formatDateTime } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import { statusLabel, categoryAccent } from "../tools/shared";
import { JobStatusBadge } from "./JobStatusBadge";
import {
  IconMenu,
  IconSettings,
  IconHistory,
  IconX,
  IconFile,
  IconDownload,
} from "./icons";
import { isTerminal, type JobSummary } from "../types";

/** Top bar: brand, workspace, running/queue indicators, history, settings. */
export function Topbar() {
  const { jobs, setQueueOpen, queueOpen, setHistoryOpen, config } = useWorkspace();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [health, setHealth] = useState<{
    ok: boolean;
    time: string;
    workspace?: string;
    uploads_dir?: string;
    outputs_dir?: string;
  } | null>(null);
  const settingsRef = useRef<HTMLDivElement | null>(null);

  const running = useMemo(() => jobs.filter((job) => job.status === "running"), [jobs]);
  const queued = useMemo(
    () => jobs.filter((job) => !isTerminal(job.status) && job.status !== "running"),
    [jobs]
  );

  useEffect(() => {
    const handler = (event: MouseEvent) => {
      if (settingsRef.current && !settingsRef.current.contains(event.target as Node)) {
        setSettingsOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const openSettings = async () => {
    const next = !settingsOpen;
    setSettingsOpen(next);
    if (next) {
      try {
        setHealth(await api.getHealth());
      } catch {
        setHealth(null);
      }
    }
  };

  return (
    <header className="topbar">
      <button
        type="button"
        className="btn ghost icon hamburger"
        title="Ferramentas"
        onClick={() => window.dispatchEvent(new Event("aigametools:toggle-sidebar"))}
      >
        <IconMenu size={18} />
      </button>

      <div className="brand">
        <span className="brand-mark">AI</span>
        <div>
          <span className="brand-name">AIGameTools</span>
          <span className="brand-ws">Creative Studio · geração local</span>
        </div>
      </div>

      <div className="topbar-spacer" />

      <div className="topbar-actions">
        <button
          type="button"
          className={`topbar-btn${running.length > 0 ? " running" : ""}${queueOpen ? " open" : ""}`}
          onClick={() => setQueueOpen(!queueOpen)}
          title="Fila de processamento"
        >
          {running.length > 0 && <span className="live-dot" />}
          <span className="label-text">
            {running.length > 0 ? `${running.length} executando` : "Fila"}
          </span>
          <span className={`count${queued.length > 0 ? "" : ""}`}>{queued.length}</span>
        </button>

        <button
          type="button"
          className="topbar-btn"
          onClick={() => setHistoryOpen(true)}
          title="Histórico de jobs"
        >
          <IconHistory size={16} />
          <span className="label-text">Histórico</span>
        </button>

        <div style={{ position: "relative" }} ref={settingsRef}>
          <button
            type="button"
            className={`topbar-btn${settingsOpen ? " open" : ""}`}
            onClick={openSettings}
            title="Configurações"
          >
            <IconSettings size={16} />
          </button>
          {settingsOpen && (
            <div className="popover settings-popover">
              <div className="settings-row">
                <span>Catálogo</span>
                <b>{config ? `v${config.version}` : "—"}</b>
              </div>
              <div className="settings-row">
                <span>Ferramentas</span>
                <b>{config ? Object.keys(config.tools).length : "—"}</b>
              </div>
              <div className="settings-sep" />
              <div className="settings-row">
                <span>Servidor</span>
                <b>{health?.ok ? "online" : "indisponível"}</b>
              </div>
              <div className="settings-row">
                <span>Endpoint</span>
                <b>{window.location.origin}</b>
              </div>
              <div className="settings-row">
                <span>Workspace</span>
                <b>{health?.workspace || config?.workspace || "—"}</b>
              </div>
              <div className="settings-row">
                <span>Saídas</span>
                <b>{health?.outputs_dir || config?.outputs_dir || "—"}</b>
              </div>
              <div className="settings-row">
                <span>Uploads</span>
                <b>{health?.uploads_dir || config?.uploads_dir || "—"}</b>
              </div>
              <div className="settings-row">
                <span>Última verificação</span>
                <b>{health ? formatDateTime(health.time) : "—"}</b>
              </div>
              <div className="settings-sep" />
              <div style={{ fontSize: 11.5, color: "var(--text-3)", lineHeight: 1.5 }}>
                Todos os jobs passam por uma fila única — nunca há duas ferramentas rodando ao
                mesmo tempo.
              </div>
            </div>
          )}
        </div>
      </div>

      {queueOpen && <JobQueuePanel />}
    </header>
  );
}

/** Dropdown panel listing queued / running / recently finished jobs. */
export function JobQueuePanel() {
  const { jobs, selectJob, refreshJobs, toast, setQueueOpen } = useWorkspace();
  const running = jobs.filter((job) => job.status === "running");
  const queued = jobs.filter((job) => !isTerminal(job.status) && job.status !== "running");
  const recent = jobs
    .filter((job) => isTerminal(job.status))
    .slice(0, 8);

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

  return (
    <div className="popover queue-popover">
      <div className="queue-head">
        <span>Fila de processamento</span>
        <button type="button" className="icon-btn" onClick={() => setQueueOpen(false)}>
          <IconX size={15} />
        </button>
      </div>
      <div className="queue-body">
        {running.length === 0 && queued.length === 0 && recent.length === 0 && (
          <div className="queue-empty">Nenhum job na fila.</div>
        )}

        {running.length > 0 && <div className="queue-section">Executando</div>}
        {running.map((job) => (
          <QueueRow key={job.id} job={job} onSelect={selectJob} onCancel={cancel} />
        ))}

        {queued.length > 0 && <div className="queue-section">Na fila</div>}
        {queued.map((job) => (
          <QueueRow key={job.id} job={job} onSelect={selectJob} onCancel={cancel} />
        ))}

        {recent.length > 0 && <div className="queue-section">Concluídos recentemente</div>}
        {recent.map((job) => (
          <QueueRow key={job.id} job={job} onSelect={selectJob} onCancel={cancel} />
        ))}
      </div>
    </div>
  );
}

interface QueueRowProps {
  job: JobSummary;
  onSelect: (jobId: string, opts?: { switchTool?: boolean }) => void;
  onCancel: (event: React.MouseEvent, job: JobSummary) => void;
}

function QueueRow({ job, onSelect, onCancel }: QueueRowProps) {
  const tool = useTool(job.tool);
  const artifact = job.artifacts[0];
  const cancellable = !isTerminal(job.status);

  return (
    <div
      className="queue-item"
      onClick={() => onSelect(job.id, { switchTool: true })}
      role="button"
      tabIndex={0}
    >
      <span
        className="qi-icon"
        style={{ color: categoryAccent(tool?.category || "") }}
      >
        {artifact?.type === "image" ? (
          <img
            src={artifact.url}
            alt=""
            style={{ width: 32, height: 32, borderRadius: 9, objectFit: "cover" }}
          />
        ) : (
          <IconFile size={16} />
        )}
      </span>
      <div className="qi-main">
        <div className="qi-title">{job.label || job.tool}</div>
        <div className="qi-sub">
          {statusLabel(job)} · {formatDateTime(job.created)}
          {job.error ? ` · ${job.error}` : ""}
        </div>
      </div>
      <JobStatusBadge status={job.status} queuePosition={job.queue_position} />
      {cancellable && (
        <button
          type="button"
          className="icon-btn"
          title="Cancelar"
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
