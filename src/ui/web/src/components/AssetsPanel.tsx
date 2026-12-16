import { useEffect, useMemo, useState } from "react";
import { useWorkspace, useTool } from "../state/store";
import { ArtifactThumb } from "./AssetThumb";
import {
  artifactsForAssetFilter,
  assetCardTitle,
  assetName,
  jobTitle,
  statusLabel,
  visibleArtifacts,
  type AssetFilter,
} from "../tools/shared";
import { IconFile, IconStar, IconStop, IconTrash, IconX } from "./icons";
import type { Artifact, JobSummary } from "../types";

const FILTERS: { value: AssetFilter; label: string }[] = [
  { value: "", label: "Todos" },
  { value: "image", label: "Imagens" },
  { value: "audio", label: "Áudio" },
  { value: "model", label: "3D" },
  { value: "file", label: "Arquivos" },
];

/** Painel direito: biblioteca de assets (um card por job). */
export function AssetsPanel() {
  return (
    <aside className="assets-panel">
      <AssetsGrid />
    </aside>
  );
}

interface JobAssetItem {
  job: JobSummary;
  artifact: Artifact | null;
  key: string;
  assetCount: number;
}

/** Um card por job; o preview acompanha o filtro ativo. */
function buildEntries(
  jobs: JobSummary[],
  filter: AssetFilter,
  favoritesOnly: boolean,
  favorites: Record<string, boolean>
): JobAssetItem[] {
  const entries: JobAssetItem[] = [];
  for (const job of jobs) {
    if (favoritesOnly && !favorites[job.id]) continue;
    const busy = job.status === "running" || job.status === "queued";
    const assetCount = visibleArtifacts(job).length;
    if (busy) {
      if (filter === "") entries.push({ job, artifact: null, key: job.id, assetCount });
      continue;
    }
    const artifacts = artifactsForAssetFilter(job, filter);
    if (artifacts.length === 0) {
      if (filter === "") entries.push({ job, artifact: null, key: job.id, assetCount });
      continue;
    }
    const artifact = artifacts.find((item) => item.primary) || artifacts[0];
    entries.push({ job, artifact, key: job.id, assetCount });
  }
  return entries;
}

function AssetsGrid() {
  const {
    jobs,
    selectedJobId,
    selectJob,
    favorites,
    toggleFavorite,
    deleteJob,
    cancelJob,
  } = useWorkspace();
  const [filter, setFilter] = useState<AssetFilter>("");
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<JobAssetItem | null>(null);
  const entries = useMemo(
    () => buildEntries(jobs, filter, favoritesOnly, favorites),
    [jobs, filter, favoritesOnly, favorites]
  );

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
        <button
          type="button"
          className={`chip${favoritesOnly ? " active" : ""}`}
          aria-pressed={favoritesOnly}
          onClick={() => setFavoritesOnly((value) => !value)}
        >
          <IconStar size={12} fill={favoritesOnly ? "currentColor" : "none"} /> Favoritos
        </button>
      </div>
      <div className="assets-grid">
        {entries.length === 0 && (
          <div className="assets-empty">
            <IconFile size={22} />
            <p>
              {favoritesOnly
                ? "Nenhum job favorito ainda."
                : "Nenhum asset ainda. Gere algo e aparece aqui."}
            </p>
          </div>
        )}
        {entries.map((entry) => (
          <AssetCard
            key={entry.key}
            entry={entry}
            active={selectedJobId === entry.job.id}
            favorite={!!favorites[entry.job.id]}
            onSelect={() => {
              selectJob(entry.job.id, {
                switchTool: false,
                assetKey: entry.artifact ? `${entry.job.id}:${entry.artifact.url}` : undefined,
              });
            }}
            onFavorite={() => toggleFavorite(entry.job.id)}
            onCancel={() => void cancelJob(entry.job.id)}
            onDelete={() => setPendingDelete(entry)}
          />
        ))}
      </div>
      {pendingDelete && (
        <DeleteJobModal
          entry={pendingDelete}
          onClose={() => setPendingDelete(null)}
          onConfirm={(deleteFiles) => deleteJob(pendingDelete.job.id, deleteFiles)}
        />
      )}
    </>
  );
}

interface AssetCardProps {
  entry: JobAssetItem;
  active: boolean;
  favorite: boolean;
  onSelect: () => void;
  onFavorite: () => void;
  onCancel: () => void;
  onDelete: () => void;
}

function AssetCard({
  entry,
  active,
  favorite,
  onSelect,
  onFavorite,
  onCancel,
  onDelete,
}: AssetCardProps) {
  const { job, artifact, assetCount } = entry;
  const tool = useTool(job.tool);
  const busy = job.status === "running" || job.status === "queued";
  const displayName = assetCardTitle(job, artifact);
  const jobDisplayName = jobTitle({ title: job.title, label: job.label, tool: job.tool });

  return (
    <div
      className={`asset-card${active ? " active" : ""}`}
      onClick={onSelect}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelect();
        }
      }}
      role="button"
      tabIndex={0}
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
      title={`${jobDisplayName}${artifact ? ` · ${assetName(artifact)}` : ""} · ${tool?.label || job.tool} · ${job.id}`}
    >
      <span className={`asset-thumb${artifact?.type === "image" ? " media" : ""}`}>
        {busy ? (
          <span className="spinner" />
        ) : artifact ? (
          <ArtifactThumb artifact={artifact} thumbnailUrl={job.thumbnail_url} />
        ) : (
          <IconFile size={20} />
        )}
        {assetCount > 1 && (
          <span className="asset-count" title={`${assetCount} assets neste job`}>
            {assetCount}
          </span>
        )}
      </span>
      <div className="asset-card-actions">
        {busy ? (
          <button
            type="button"
            className="asset-action-btn"
            title="Cancelar job"
            aria-label={`Cancelar job ${displayName}`}
            draggable={false}
            onClick={(event) => {
              event.stopPropagation();
              onCancel();
            }}
          >
            <IconStop size={13} />
          </button>
        ) : (
          <>
            <button
              type="button"
              className={`asset-action-btn favorite${favorite ? " active" : ""}`}
              title={favorite ? "Remover dos favoritos" : "Favoritar job"}
              aria-label={favorite ? `Remover ${displayName} dos favoritos` : `Favoritar ${displayName}`}
              aria-pressed={favorite}
              draggable={false}
              onClick={(event) => {
                event.stopPropagation();
                onFavorite();
              }}
            >
              <IconStar size={13} fill={favorite ? "currentColor" : "none"} />
            </button>
            <button
              type="button"
              className="asset-action-btn danger"
              title="Remover job"
              aria-label={`Remover job ${displayName}`}
              draggable={false}
              onClick={(event) => {
                event.stopPropagation();
                onDelete();
              }}
            >
              <IconTrash size={13} />
            </button>
          </>
        )}
      </div>
      <span className="asset-name">{displayName}</span>
      <span className="asset-sub">
        {busy ? statusLabel(job) : artifact ? artifact.name : tool?.label || job.tool}
      </span>
      {!busy && job.status !== "done" && job.status !== "queued" && job.status !== "running" && (
        <span className={`asset-state state-${job.status}`}>
          {job.status === "error" ? "erro" : job.status}
        </span>
      )}
    </div>
  );
}

interface DeleteJobModalProps {
  entry: JobAssetItem;
  onClose: () => void;
  onConfirm: (deleteFiles: boolean) => Promise<boolean>;
}

function DeleteJobModal({ entry, onClose, onConfirm }: DeleteJobModalProps) {
  const { job } = entry;
  const [deleteFiles, setDeleteFiles] = useState(true);
  const [busy, setBusy] = useState(false);
  const displayName = jobTitle({ title: job.title, label: job.label, tool: job.tool });

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [busy, onClose]);

  const handleConfirm = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const ok = await onConfirm(deleteFiles);
      if (ok) onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <div
        className="confirm-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-job-title"
      >
        <header className="settings-head">
          <div>
            <h2 id="delete-job-title" className="settings-title">
              Remover job
            </h2>
            <p className="settings-subtitle">
              {displayName} · {job.id}
            </p>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            disabled={busy}
            title="Fechar (Esc)"
            aria-label="Fechar"
          >
            <IconX size={17} />
          </button>
        </header>
        <div className="confirm-body">
          <p>Este job será removido do histórico e da biblioteca de assets.</p>
          <label className="confirm-check">
            <input
              type="checkbox"
              checked={deleteFiles}
              disabled={busy}
              onChange={(event) => setDeleteFiles(event.target.checked)}
            />
            <span>Excluir também os arquivos relacionados ao job</span>
          </label>
          {!deleteFiles && (
            <p className="hint">Os arquivos gerados serão mantidos no disco.</p>
          )}
        </div>
        <footer className="confirm-actions">
          <button type="button" className="btn subtle" onClick={onClose} disabled={busy}>
            Cancelar
          </button>
          <button type="button" className="btn danger" onClick={() => void handleConfirm()} disabled={busy}>
            {busy ? "Removendo…" : "Remover"}
          </button>
        </footer>
      </div>
    </div>
  );
}
