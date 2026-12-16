import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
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

function entryForJob(job: JobSummary, filter: AssetFilter): JobAssetItem {
  const assetCount = visibleArtifacts(job).length;
  const busy = job.status === "running" || job.status === "queued";
  if (busy) {
    return { job, artifact: null, key: job.id, assetCount };
  }
  const artifacts = artifactsForAssetFilter(job, filter);
  const artifact = artifacts.find((item) => item.primary) || artifacts[0] || null;
  return { job, artifact, key: job.id, assetCount };
}

const PAGE_SIZE = 10;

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
  const [items, setItems] = useState<JobSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);
  const gridRef = useRef<HTMLDivElement | null>(null);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const seqRef = useRef(0);
  const loadedCountRef = useRef(0);
  const previousKeysRef = useRef<{ query: string; sync: string } | null>(null);

  const queryKey = `${filter}:${favoritesOnly ? 1 : 0}:${reloadTick}`;
  const jobsSignature = useMemo(
    () =>
      jobs
        .map((job) => `${job.id}:${job.status}:${job.title || ""}:${job.artifacts.length}`)
        .join("|"),
    [jobs]
  );
  const favoritesSignature = favoritesOnly
    ? Object.keys(favorites)
        .filter((id) => favorites[id])
        .sort()
        .join(",")
    : "";
  const syncKey = `${jobsSignature}|${favoritesSignature}`;

  useEffect(() => {
    const previous = previousKeysRef.current;
    const queryChanged = !previous || previous.query !== queryKey;
    const syncChanged = !previous || previous.sync !== syncKey;
    previousKeysRef.current = { query: queryKey, sync: syncKey };
    if (!queryChanged && !syncChanged) return;
    const seq = ++seqRef.current;
    const reset = queryChanged;
    const limit = reset ? PAGE_SIZE : Math.max(PAGE_SIZE, loadedCountRef.current);
    if (reset && gridRef.current) gridRef.current.scrollTop = 0;
    setLoading(true);
    setError(null);
    if (reset) {
      setItems([]);
      setTotal(0);
      loadedCountRef.current = 0;
    }
    api
      .listAssetJobsPage(limit, 0, filter, favoritesOnly)
      .then((data) => {
        if (seq !== seqRef.current) return;
        setItems(data.jobs);
        setTotal(data.total);
        loadedCountRef.current = data.jobs.length;
      })
      .catch((err) => {
        if (seq !== seqRef.current) return;
        setError(err instanceof Error ? err.message : String(err));
        if (reset) {
          setItems([]);
          setTotal(0);
        }
      })
      .finally(() => {
        if (seq === seqRef.current) setLoading(false);
      });
  }, [queryKey, syncKey, filter, favoritesOnly]);

  const loadMore = useCallback(async () => {
    if (loading || items.length >= total) return;
    const seq = seqRef.current;
    const offset = items.length;
    setLoading(true);
    setError(null);
    try {
      const data = await api.listAssetJobsPage(PAGE_SIZE, offset, filter, favoritesOnly);
      if (seq !== seqRef.current) return;
      setItems((current) => {
        const seen = new Set(current.map((job) => job.id));
        const merged = [...current, ...data.jobs.filter((job) => !seen.has(job.id))];
        loadedCountRef.current = merged.length;
        return merged;
      });
      setTotal(data.total);
    } catch (err) {
      if (seq === seqRef.current) {
        setError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [favoritesOnly, filter, items.length, loading, total]);

  const hasMore = items.length < total;

  useEffect(() => {
    const sentinel = sentinelRef.current;
    const root = gridRef.current;
    if (!sentinel || !root || !hasMore || error) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) void loadMore();
      },
      { root, rootMargin: "120px" }
    );
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [hasMore, error, loadMore]);

  const entries = useMemo(() => items.map((job) => entryForJob(job, filter)), [items, filter]);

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
      <div className="assets-grid" ref={gridRef}>
        {loading && entries.length === 0 && !error && (
          <div className="assets-empty">
            <span className="spinner" />
            <p>Carregando assets…</p>
          </div>
        )}
        {!loading && !error && entries.length === 0 && (
          <div className="assets-empty">
            <IconFile size={22} />
            <p>
              {favoritesOnly
                ? "Nenhum job favorito ainda."
                : "Nenhum asset ainda. Gere algo e aparece aqui."}
            </p>
          </div>
        )}
        {error && entries.length === 0 && (
          <div className="assets-empty">
            <IconFile size={22} />
            <p>Falha ao carregar assets: {error}</p>
            <button
              type="button"
              className="btn subtle small"
              onClick={() => setReloadTick((value) => value + 1)}
            >
              Tentar novamente
            </button>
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
        {hasMore && !error && (
          <div ref={sentinelRef} className="assets-sentinel">
            {loading && (
              <>
                <span className="spinner" /> Carregando…
              </>
            )}
          </div>
        )}
        {error && entries.length > 0 && (
          <div className="assets-sentinel">
            Falha ao carregar mais.
            <button
              type="button"
              className="btn subtle small"
              onClick={() => void loadMore()}
            >
              Tentar novamente
            </button>
          </div>
        )}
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
