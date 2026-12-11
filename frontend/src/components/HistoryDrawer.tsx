import { useMemo, useState } from "react";
import { formatDateTime } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import { JobStatusBadge } from "./JobStatusBadge";
import { IconX, IconRefresh, IconDownload } from "./icons";
import { isTerminal, type JobStatus } from "../types";

const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Todos os estados" },
  { value: "running", label: "Em execução" },
  { value: "queued", label: "Na fila" },
  { value: "done", label: "Concluído" },
  { value: "error", label: "Erro" },
  { value: "canceled", label: "Cancelado" },
  { value: "interrupted", label: "Interrompido" },
];

/** Right slide-over with the full job history (last 100). */
export function HistoryDrawer() {
  const { historyOpen, setHistoryOpen, jobs, selectJob, refreshJobs, config } = useWorkspace();
  const [statusFilter, setStatusFilter] = useState("");
  const [toolFilter, setToolFilter] = useState("");

  const filtered = useMemo(
    () =>
      jobs.filter(
        (job) =>
          (!statusFilter || job.status === statusFilter) && (!toolFilter || job.tool === toolFilter)
      ),
    [jobs, statusFilter, toolFilter]
  );

  if (!historyOpen) return null;

  return (
    <>
      <div className="drawer-scrim" onClick={() => setHistoryOpen(false)} />
      <aside className="drawer">
        <div className="drawer-head">
          <h2>Histórico</h2>
          <button
            type="button"
            className="icon-btn"
            title="Atualizar"
            onClick={() => void refreshJobs()}
          >
            <IconRefresh size={15} />
          </button>
          <button type="button" className="icon-btn" onClick={() => setHistoryOpen(false)}>
            <IconX size={15} />
          </button>
        </div>
        <div className="history-filter">
          <select value={toolFilter} onChange={(event) => setToolFilter(event.target.value)}>
            <option value="">Todas as ferramentas</option>
            {Object.values(config?.tools || {}).map((tool) => (
              <option key={tool.id} value={tool.id}>
                {tool.label}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value as JobStatus | "")}
          >
            {STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <div className="drawer-body">
          {filtered.length === 0 && (
            <div className="queue-empty">Nenhum job encontrado.</div>
          )}
          {filtered.map((job) => (
            <HistoryRow key={job.id} jobId={job.id} onSelect={() => selectJob(job.id, { switchTool: true })} />
          ))}
        </div>
      </aside>
    </>
  );
}

function HistoryRow({ jobId, onSelect }: { jobId: string; onSelect: () => void }) {
  const { jobs } = useWorkspace();
  const job = jobs.find((item) => item.id === jobId);
  const tool = useTool(job?.tool || null);
  if (!job) return null;
  const artifact = job.artifacts[0];

  return (
    <div className="history-item" onClick={onSelect} role="button" tabIndex={0}>
      {artifact?.type === "image" ? (
        <img
          src={artifact.url}
          alt=""
          style={{
            width: 40,
            height: 40,
            borderRadius: 9,
            objectFit: "cover",
            background: "var(--surface-3)",
            flex: "none",
          }}
        />
      ) : (
        <span
          className="qi-icon"
          style={{
            width: 40,
            height: 40,
            borderRadius: 9,
            background: "var(--surface-3)",
            display: "grid",
            placeItems: "center",
            color: "var(--text-3)",
            flex: "none",
          }}
        >
          {tool?.ui?.icon === "music" ? "♪" : "•"}
        </span>
      )}
      <div className="hi-main">
        <div className="hi-title">{job.label || job.tool}</div>
        <div className="hi-sub">
          {formatDateTime(job.created)} · {job.id}
          {job.error ? ` · ${job.error}` : ""}
        </div>
      </div>
      <JobStatusBadge status={job.status} queuePosition={job.queue_position} />
      {isTerminal(job.status) && job.artifacts.length > 0 && (
        <a
          className="icon-btn"
          title={`Baixar ${job.artifacts[0].name}`}
          href={`${job.artifacts[0].url}?download=1`}
          onClick={(event) => event.stopPropagation()}
        >
          <IconDownload size={14} />
        </a>
      )}
    </div>
  );
}
