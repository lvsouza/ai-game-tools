import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import { ArtifactThumb } from "./AssetThumb";
import { ElapsedTime } from "./ElapsedTime";
import {
  artifactsForAssetFilter,
  assetCardTitle,
  assetName,
  jobTitle,
  statusLabel,
  visibleArtifacts,
  type AssetFilter,
} from "../tools/shared";
import { CircleStop, File, Star, Trash2, X } from "lucide-react";
import { JobProgressBar } from "./JobProgressBar";
import type { Artifact, JobSummary } from "../types";
import { ardyStore } from "../ardy/ardyStore";

const FILTERS: { value: AssetFilter; label: string }[] = [
  { value: "", label: "All" },
  { value: "image", label: "Images" },
  { value: "audio", label: "Audio" },
  { value: "model", label: "3D" },
];

/** Right panel: asset library (one card per job). */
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
    t,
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
            {t(option.label)}
          </button>
        ))}
        <button
          type="button"
          className={`chip${favoritesOnly ? " active" : ""}`}
          aria-pressed={favoritesOnly}
          onClick={() => setFavoritesOnly((value) => !value)}
        >
          <Star size={12} fill={favoritesOnly ? "currentColor" : "none"} /> {t("Favorites")}
        </button>
      </div>
      <div className="assets-grid" ref={gridRef}>
        {loading && entries.length === 0 && !error && (
          <div className="assets-empty">
            <span className="spinner" />
            <p>{t("Loading assets…")}</p>
          </div>
        )}
        {!loading && !error && entries.length === 0 && (
          <div className="assets-empty">
            <File size={22} />
            <p>
              {favoritesOnly
                ? t("No favorite jobs yet.")
                : t("No assets yet. Generate something and it will appear here.")}
            </p>
          </div>
        )}
        {error && entries.length === 0 && (
          <div className="assets-empty">
            <File size={22} />
            <p>{t("Failed to load assets: {error}", { error })}</p>
            <button
              type="button"
              className="btn subtle small"
              onClick={() => setReloadTick((value) => value + 1)}
            >
              {t("Try again")}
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
              const isArdyEditor =
                entry.job.tool === "animation.ardy" &&
                Boolean(entry.job.ardy_editor || (entry.job.variation_count || 0) > 0);
              if (isArdyEditor) {
                ardyStore.setViewResultForJobId(null);
                selectJob(entry.job.id, {
                  switchTool: true,
                  assetKey: entry.artifact ? `${entry.job.id}:${entry.artifact.url}` : undefined,
                });
                return;
              }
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
                <span className="spinner" /> {t("Loading…")}
              </>
            )}
          </div>
        )}
        {error && entries.length > 0 && (
          <div className="assets-sentinel">
            {t("Failed to load more.")}
            <button
              type="button"
              className="btn subtle small"
              onClick={() => void loadMore()}
            >
              {t("Try again")}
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
  const { t } = useWorkspace();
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
            jobId: job.id,
            thumbnail: artifact.type === "image" ? artifact.url : job.thumbnail_url,
          })
        );
        event.dataTransfer.effectAllowed = "copy";
      }}
      title={`${jobDisplayName}${artifact ? ` · ${assetName(artifact)}` : ""} · ${tool?.label || job.tool} · ${job.id}`}
    >
      <span className={`asset-thumb${artifact?.type === "image" ? " media" : ""}`}>
        {artifact ? (
          <ArtifactThumb artifact={artifact} thumbnailUrl={job.thumbnail_url} />
        ) : busy ? (
          <span className="spinner" />
        ) : (
          <File size={20} />
        )}
        {busy && artifact && (
          <span className="asset-thumb-busy" aria-hidden="true">
            <span className="spinner" />
          </span>
        )}
        {assetCount > 1 && (
          <span className="asset-count" title={t("{count} assets in this job", { count: assetCount })}>
            {assetCount}
          </span>
        )}
      </span>
      <div className="asset-card-actions">
        {busy ? (
          <button
            type="button"
            className="asset-action-btn"
            title={t("Cancel job")}
            aria-label={t("Cancel job {name}", { name: displayName })}
            draggable={false}
            onClick={(event) => {
              event.stopPropagation();
              onCancel();
            }}
          >
            <CircleStop size={13} />
          </button>
        ) : (
          <>
            <button
              type="button"
              className={`asset-action-btn favorite${favorite ? " active" : ""}`}
              title={favorite ? t("Remove from favorites") : t("Favorite job")}
              aria-label={
                favorite
                  ? t("Remove {name} from favorites", { name: displayName })
                  : t("Favorite {name}", { name: displayName })
              }
              aria-pressed={favorite}
              draggable={false}
              onClick={(event) => {
                event.stopPropagation();
                onFavorite();
              }}
            >
              <Star size={13} fill={favorite ? "currentColor" : "none"} />
            </button>
            <button
              type="button"
              className="asset-action-btn danger"
              title={t("Remove job")}
              aria-label={t("Remove job {name}", { name: displayName })}
              draggable={false}
              onClick={(event) => {
                event.stopPropagation();
                onDelete();
              }}
            >
              <Trash2 size={13} />
            </button>
          </>
        )}
      </div>
      <span className="asset-name">{displayName}</span>
      <span className="asset-sub">
        {busy ? (
          <>
            {statusLabel(job)}
            {job.status === "running" && job.started && <ElapsedTime started={job.started} />}
          </>
        ) : artifact ? (
          artifact.name
        ) : (
          tool?.label || job.tool
        )}
      </span>
      {job.status === "running" && <JobProgressBar progress={job.progress} compact />}
      {!busy && job.status !== "done" && job.status !== "queued" && job.status !== "running" && (
        <span className={`asset-state state-${job.status}`}>
          {job.status === "error" ? t("error") : job.status}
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
  const { t } = useWorkspace();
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
              {t("Remove job")}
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
            title={t("Close (Esc)")}
            aria-label={t("Close")}
          >
            <X size={17} />
          </button>
        </header>
        <div className="confirm-body">
          <p>{t("This job will be removed from history and the asset library.")}</p>
          <label className="confirm-check">
            <input
              type="checkbox"
              checked={deleteFiles}
              disabled={busy}
              onChange={(event) => setDeleteFiles(event.target.checked)}
            />
            <span>{t("Also delete the files related to the job")}</span>
          </label>
          {!deleteFiles && (
            <p className="hint">{t("The generated files will be kept on disk.")}</p>
          )}
        </div>
        <footer className="confirm-actions">
          <button type="button" className="btn subtle" onClick={onClose} disabled={busy}>
            {t("Cancel")}
          </button>
          <button type="button" className="btn danger" onClick={() => void handleConfirm()} disabled={busy}>
            {busy ? t("Removing…") : t("Remove")}
          </button>
        </footer>
      </div>
    </div>
  );
}
