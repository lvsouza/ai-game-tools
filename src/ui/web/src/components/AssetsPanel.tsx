import { useMemo, useState } from "react";
import { api, formatDateTime, formatSize, elapsedSeconds } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import { useJobDetail } from "../hooks/useJobDetail";
import { JobStatusBadge } from "./JobStatusBadge";
import { useArtifactActions } from "./ArtifactViews";
import { ArtifactThumb } from "./AssetThumb";
import { statusLabel } from "../tools/shared";
import { IconFile, IconDownload, IconRefresh, IconX } from "./icons";
import type { Artifact, JobSummary } from "../types";

type TypeFilter = "" | "image" | "audio" | "model" | "file";

const FILTERS: { value: TypeFilter; label: string }[] = [
  { value: "", label: "Todos" },
  { value: "image", label: "Imagens" },
  { value: "audio", label: "Áudio" },
  { value: "model", label: "3D" },
  { value: "file", label: "Arquivos" },
];

/** Painel direito: biblioteca de assets (grade) + detalhes do selecionado. */
export function AssetsPanel() {
  const { assetsTab, setAssetsTab } = useWorkspace();
  return (
    <aside className="assets-panel">
      <header className="assets-tabs">
        <button
          type="button"
          className={`assets-tab${assetsTab === "assets" ? " active" : ""}`}
          onClick={() => setAssetsTab("assets")}
        >
          Assets
        </button>
        <button
          type="button"
          className={`assets-tab${assetsTab === "details" ? " active" : ""}`}
          onClick={() => setAssetsTab("details")}
        >
          Detalhes
        </button>
      </header>
      {assetsTab === "assets" ? <AssetsGrid /> : <DetailsTab />}
    </aside>
  );
}

interface AssetItem {
  job: JobSummary;
  artifact: Artifact | null;
  key: string;
}

/** Uma entrada por job: artifact primário (ou placeholder do estado). */
function buildEntries(jobs: JobSummary[], filter: TypeFilter): AssetItem[] {
  const entries: AssetItem[] = [];
  for (const job of jobs) {
    if (job.status === "running" || job.status === "queued") {
      if (filter === "") entries.push({ job, artifact: null, key: job.id });
      continue;
    }
    for (const artifact of job.artifacts) {
      if (filter === "" || artifact.type === filter || (filter === "file" && !["image", "audio", "model"].includes(artifact.type))) {
        entries.push({ job, artifact, key: `${job.id}:${artifact.url}` });
      }
    }
    if (job.artifacts.length === 0 && filter === "") {
      entries.push({ job, artifact: null, key: job.id });
    }
  }
  return entries;
}

function AssetsGrid() {
  const { jobs, selectJob, toast } = useWorkspace();
  const [filter, setFilter] = useState<TypeFilter>("");
  const entries = useMemo(() => buildEntries(jobs, filter), [jobs, filter]);

  return (
    <>
      <div className="assets-filter">
        {FILTERS.map((option) => (
          <button
            key={option.value}
            type="button"
            className={`chip${filter === option.value ? " active" : ""}`}
            onClick={() => setFilter(option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>
      <div className="assets-grid">
        {entries.length === 0 && (
          <div className="assets-empty">
            <IconFile size={22} />
            <p>Nenhum asset ainda. Gere algo e aparece aqui.</p>
          </div>
        )}
        {entries.map((entry) => (
          <AssetCard key={entry.key} entry={entry} onSelect={() => {
            if (entry.job.status === "error") {
              toast("Esse job falhou — veja os detalhes.", "error");
            }
            selectJob(entry.job.id, {
              switchTool: false,
              assetKey: entry.key,
            });
          }} />
        ))}
      </div>
    </>
  );
}

function AssetCard({ entry, onSelect }: { entry: AssetItem; onSelect: () => void }) {
  const { job, artifact } = entry;
  const tool = useTool(job.tool);
  const active = useAssetSelected(job.id, entry.key, artifact?.primary === true);
  const busy = job.status === "running" || job.status === "queued";

  return (
    <button
      type="button"
      className={`asset-card${active ? " active" : ""}`}
      onClick={onSelect}
      draggable={!!artifact}
      onDragStart={(event) => {
        if (!artifact || !event.dataTransfer) return;
        event.dataTransfer.setData(
          "application/x-aigametools-asset",
          JSON.stringify({
            url: artifact.url,
            name: artifact.name,
            type: artifact.type,
            thumbnail: artifact.type === "image" ? artifact.url : job.thumbnail_url,
          })
        );
        event.dataTransfer.effectAllowed = "copy";
      }}
      title={`${tool?.label || job.tool} · ${job.id}`}
    >
      <span className={`asset-thumb${artifact?.type === "image" ? " media" : ""}`}>
        {busy ? (
          <span className="spinner" />
        ) : artifact ? (
          <ArtifactThumb artifact={artifact} thumbnailUrl={job.thumbnail_url} />
        ) : (
          <IconFile size={20} />
        )}
      </span>
      <span className="asset-name">{artifact ? artifact.name : job.label || job.tool}</span>
      <span className="asset-sub">
        {busy ? statusLabel(job) : tool?.label || job.tool}
      </span>
      {!busy && job.status !== "done" && job.status !== "queued" && job.status !== "running" && (
        <span className={`asset-state state-${job.status}`}>
          {job.status === "error" ? "erro" : job.status}
        </span>
      )}
    </button>
  );
}

function useAssetSelected(jobId: string, key: string, primary: boolean): boolean {
  const { selectedJobId, selectedAssetKey } = useWorkspace();
  if (selectedJobId !== jobId) return false;
  return selectedAssetKey ? selectedAssetKey === key : primary;
}

/** Aba Detalhes: informação contextual do job selecionado + ações. */
function DetailsTab() {
  const { selectedJobId, selectedAssetKey, selectJob, jobs, refreshJobs, toast, setValue } =
    useWorkspace();
  const job = useJobDetail(selectedJobId);
  const summary = jobs.find((item) => item.id === selectedJobId) || null;
  const tool = useTool(job?.tool || summary?.tool || null);
  const artifact = job
    ? job.artifacts.find(
        (item) => `${job.id}:${item.url}` === selectedAssetKey
      ) ||
      job.artifacts.find((item) => item.primary) ||
      job.artifacts[0] ||
      null
    : null;
  const actions = useArtifactActions(artifact, job?.tool ?? null, job);

  if (!selectedJobId) {
    return (
      <div className="assets-empty">
        <IconFile size={22} />
        <p>Selecione um asset na aba Assets para ver os detalhes.</p>
      </div>
    );
  }
  if (!job) {
    return (
      <div className="assets-empty">
        <span className="spinner" />
        <p>Carregando job…</p>
      </div>
    );
  }

  const restoreParams = () => {
    if (!job.values || !tool) return;
    for (const field of tool.fields || []) {
      const value = job.values[field.name];
      if (value !== undefined) setValue(tool.id, field.name, value);
    }
    toast("Parâmetros restaurados no formulário.", "ok");
  };

  const cancelJob = async () => {
    try {
      await api.cancelJob(job.id);
      toast("Cancelamento solicitado.", "info");
      void refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  };

  const duration = elapsedSeconds(job.started, job.finished);

  return (
    <div className="details-body">
      <div className="details-head">
        <JobStatusBadge status={job.status} queuePosition={job.queue_position} />
        <button type="button" className="icon-btn" title="Fechar (limpa seleção)" onClick={() => selectJob(null)}>
          <IconX size={14} />
        </button>
      </div>

      {artifact?.type === "image" && (
        <a className="details-preview" href={artifact.url} target="_blank" rel="noopener">
          <img src={artifact.url} alt={artifact.name} loading="lazy" draggable={false} />
        </a>
      )}
      {artifact?.type === "model" && job.thumbnail_url && (
        <a
          className="details-preview model"
          href={artifact.url}
          target="_blank"
          rel="noopener"
          style={{ backgroundImage: `url("${job.thumbnail_url}")` }}
          aria-label={artifact.name}
        />
      )}
      {job.error && <div className="error-banner"><span>{job.error}</span></div>}

      <div className="details-rows">
        <DetailRow label="Arquivo" value={artifact ? artifact.name : "—"} />
        <DetailRow label="Ferramenta" value={tool?.label || job.tool} />
        {job.stage && <DetailRow label="Etapa" value={job.stage} />}
        {job.parent_job_id && <DetailRow label="Origem" value={job.parent_job_id} />}
        <DetailRow label="Criado" value={formatDateTime(job.created)} />
        {job.finished && <DetailRow label="Concluído" value={formatDateTime(job.finished)} />}
        {duration !== null && <DetailRow label="Duração" value={`${duration}s`} />}
        {artifact && <DetailRow label="Formato" value={artifact.mime || artifact.type} />}
        {artifact && <DetailRow label="Tamanho" value={formatSize(artifact.size)} />}
        <DetailRow label="Job" value={job.id} />
      </div>

      {job.values && Object.keys(job.values).length > 0 && (
        <div className="details-params">
          <span className="section-title">Parâmetros</span>
          <div className="log-view compact">
            {Object.entries(job.values).map(([key, value]) => (
              <div key={key}>
                <b>{key}</b> = {String(value)}
              </div>
            ))}
            {job.advanced && <div><b>advanced</b> = {job.advanced}</div>}
          </div>
        </div>
      )}

      <div className="details-actions">
        {artifact && (
          <a className="btn subtle small" href={`${artifact.url}?download=1`}>
            <IconDownload size={14} /> Baixar
          </a>
        )}
        {tool && job.values && Object.keys(job.values).length > 0 && (
          <button type="button" className="btn subtle small" onClick={restoreParams}>
            <IconRefresh size={14} /> Restaurar parâmetros
          </button>
        )}
        {!isTerminalStatus(job.status) && (
          <button type="button" className="btn subtle small" onClick={cancelJob}>
            <IconX size={14} /> Cancelar job
          </button>
        )}
      </div>

      {actions.length > 0 && (
        <div className="details-chain">
          <span className="section-title">Enviar para…</span>
          <div className="details-chain-list">
            {actions.map((action) => {
              const Icon = action.icon;
              return (
                <button key={action.id} type="button" className="va-chain" onClick={action.run} title={action.label}>
                  <Icon size={14} />
                  <span>{action.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

function isTerminalStatus(status: string): boolean {
  return ["done", "error", "canceled", "interrupted"].includes(status);
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="detail-row">
      <span className="dr-label">{label}</span>
      <span className="dr-value" title={value}>{value}</span>
    </div>
  );
}
