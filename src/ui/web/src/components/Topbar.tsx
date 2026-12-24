import { useEffect, useMemo, useState } from "react";
import { api, formatDateTime } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import { statusLabel, categoryAccent, jobTitle, visibleArtifacts } from "../tools/shared";
import { JobStatusBadge } from "./JobStatusBadge";
import { JobProgressBar } from "./JobProgressBar";
import { ArtifactThumb } from "./AssetThumb";
import {
  Bell,
  CircleX,
  Download,
  File,
  Library,
  Menu,
  Pause,
  Play,
  RefreshCw,
  Settings,
  X,
} from "lucide-react";
import {
  isTerminal,
  type DependencyOperation,
  type DependencyTool,
  type JobSummary,
} from "../types";
import { TypeSwitch } from "./TypeSwitch";
import { HardwareStatus } from "./HardwareStatus";
import { UpdateIndicator } from "./UpdateIndicator";
import { ardyStore } from "../ardy/ardyStore";
import { flushArdySession } from "../ardy/session";

/** Top bar: brand, workspace, queue+history (single popover), assets, settings. */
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
    dependencies,
    t,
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
  const downloadCount =
    (dependencies?.operations?.length || 0) + (dependencies?.queue?.length || 0);
  const activeCount = running.length + queued.length + downloadCount;

  // Real workspace for the top bar label.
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
          title={configOpen ? t("Collapse creation panel") : t("Open creation panel")}
          aria-expanded={configOpen}
          onClick={toggleConfig}
        >
          <Menu size={18} />
        </button>

        <div className="brand">
          <span className="brand-mark">AI</span>
          <div>
            <span className="brand-name">AIGameTools</span>
            <span
              className="brand-ws"
              title={selectedJobName || health?.workspace || config?.workspace || ""}
            >
              {workspaceLabel(health?.workspace || config?.workspace, selectedJobName, t)}
            </span>
          </div>
        </div>
      </div>

      <TypeSwitch />

      <div className="topbar-actions">
        <UpdateIndicator />

        <a
          className="topbar-btn"
          href="https://github.com/lvsouza/ai-game-tools"
          target="_blank"
          rel="noopener noreferrer"
          title={t("GitHub repository")}
          aria-label={t("GitHub repository")}
        >
          <GithubIcon />
        </a>

        <a
          className="topbar-btn"
          href="https://youtube.com/@QuaseGameDev"
          target="_blank"
          rel="noopener noreferrer"
          title={t("YouTube channel")}
          aria-label={t("YouTube channel")}
        >
          <YoutubeIcon />
        </a>

        <HardwareStatus />

        <button
          type="button"
          className={`topbar-btn${running.length > 0 ? " running" : ""}${historyOpen ? " open" : ""}`}
          onClick={() => setHistoryOpen(!historyOpen)}
          title={t("Job queue and history")}
          data-history-toggle
        >
          {running.length > 0 && <span className="live-dot" />}
          <Bell size={16} />
          {activeCount > 0 && <span className="count">{activeCount}</span>}
        </button>

        <button
          type="button"
          className={`topbar-btn${settingsOpen ? " open" : ""}`}
          onClick={() => openSettings("general")}
          title={t("Settings")}
        >
          <Settings size={16} />
        </button>

        <button
          type="button"
          className={`topbar-btn${assetsOpen ? " open" : ""}`}
          onClick={toggleAssets}
          title={assetsOpen ? t("Collapse assets") : t("Show assets")}
          aria-expanded={assetsOpen}
        >
          <Library size={16} />
        </button>
      </div>

      {historyOpen && <HistoryPopover />}
      </header>

    </>
  );
}

function GithubIcon() {
  return (
    <svg width={16} height={16} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12" />
    </svg>
  );
}

function YoutubeIcon() {
  return (
    <svg width={16} height={16} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z" />
    </svg>
  );
}

const HISTORY_PAGE = 10;

/**
 * Single popover: "Queue" group (only when there are active jobs) and
 * server-paginated "History" group (10 per page + "See more").
 */
export function HistoryPopover() {
  const {
    jobs,
    selectJob,
    refreshJobs,
    toast,
    setHistoryOpen,
    dependencies,
    pauseOperation,
    resumeOperation,
    cancelOperation,
    t,
  } = useWorkspace();
  const running = jobs.filter((job) => job.status === "running");
  const queued = jobs.filter((job) => !isTerminal(job.status) && job.status !== "running");
  const downloads: DependencyOperation[] = [
    ...(dependencies?.operations || []),
    ...(dependencies?.queue || []),
  ];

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
        t("Failed to load history: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    } finally {
      setLoading(false);
    }
  };

  // Reloads the first page when the popover opens.
  useEffect(() => {
    void loadPage(0);
    void refreshJobs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cancel = async (event: React.MouseEvent, job: JobSummary) => {
    event.stopPropagation();
    try {
      await api.cancelJob(job.id);
      toast(t("Cancellation requested."), "info");
      void refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  };

  const hasMore = loaded < total;

  return (
    <div className="popover queue-popover">
      <div className="queue-head">
        <span>{t("Queue and history")}</span>
        <div style={{ display: 'flex' }}>
          <button
            type="button"
            className="icon-btn"
            title={t("Refresh")}
            onClick={() => {
              void loadPage(0);
              void refreshJobs();
            }}
          >
            <RefreshCw size={15} />
          </button>
          <button type="button" className="icon-btn" onClick={() => setHistoryOpen(false)}>
            <X size={15} />
          </button>
        </div>
      </div>
      <div className="queue-body">
        {running.length === 0 &&
          queued.length === 0 &&
          downloads.length === 0 &&
          history.length === 0 &&
          !loading && <div className="queue-empty">{t("No jobs yet.")}</div>}

        {downloads.length > 0 && (
          <>
            <div className="queue-section">{t("Downloads")}</div>
            {downloads.map((op) => (
              <DownloadRow
                key={op.id}
                op={op}
                dependencies={dependencies?.tools || []}
                onPause={() => void pauseOperation(op.id).catch((error) => toast(String(error), "error"))}
                onResume={() => void resumeOperation(op.id).catch((error) => toast(String(error), "error"))}
                onCancel={() => void cancelOperation(op.id).catch((error) => toast(String(error), "error"))}
              />
            ))}
          </>
        )}

        {running.length + queued.length > 0 && (
          <>
            <div className="queue-section">{t("Queue")}</div>
            {running.map((job) => (
              <QueueRow
                key={job.id}
                job={job}
                onSelect={(jobId) => {
                  if (
                    job.tool === "animation.ardy" &&
                    ardyStore.getSnapshot().editorJobId === jobId
                  ) {
                    ardyStore.setViewMode("preview");
                  }
                  flushArdySession();
                  selectJob(jobId, { switchTool: false });
                }}
                onCancel={cancel}
              />
            ))}
            {queued.map((job) => (
              <QueueRow
                key={job.id}
                job={job}
                onSelect={(jobId) => {
                  if (
                    job.tool === "animation.ardy" &&
                    ardyStore.getSnapshot().editorJobId === jobId
                  ) {
                    ardyStore.setViewMode("preview");
                  }
                  flushArdySession();
                  selectJob(jobId, { switchTool: false });
                }}
                onCancel={cancel}
              />
            ))}
          </>
        )}

        <div className="queue-section">{t("History")}</div>
        {history.map((job) => (
          <QueueRow
            key={job.id}
            job={job}
            onSelect={(jobId) => {
              if (
                job.tool === "animation.ardy" &&
                ardyStore.getSnapshot().editorJobId === jobId
              ) {
                ardyStore.setViewMode("preview");
              }
              flushArdySession();
              // history: restores the asset form and locks the fields
              selectJob(jobId, { switchTool: false });
            }}
          />
        ))}
        {loading && (
          <div className="queue-empty">
            <span className="spinner" /> {t("Loading…")}
          </div>
        )}
        {!loading && history.length === 0 && running.length + queued.length === 0 && (
          <div className="queue-empty">{t("No completed work yet.")}</div>
        )}
        {!loading && history.length > 0 && (
          <div className="queue-more">
            <span className="muted">
              {t("{loaded}/{total} completed", { loaded, total })}
            </span>
            {hasMore && (
              <button type="button" className="btn subtle small" onClick={() => void loadPage(loaded)}>
                {t("See more")}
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
  const { t } = useWorkspace();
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
          <File size={16} />
        )}
      </span>
      <div className="qi-main">
        <div className="qi-title">{jobTitle({ title: job.title, label: job.label, tool: job.tool })}</div>
        <div className="qi-sub">
          {statusLabel(job)} · {formatDateTime(job.created)}
          {job.error ? ` · ${job.error}` : ""}
        </div>
        {job.status === "running" && <JobProgressBar progress={job.progress} />}
      </div>
      <JobStatusBadge status={job.status} queuePosition={job.queue_position} started={job.started} />
      {cancellable && onCancel && (
        <button
          type="button"
          className="icon-btn"
          title={t("Cancel job")}
          aria-label={t("Cancel job {tool}", { tool: job.tool })}
          onClick={(event) => onCancel(event, job)}
        >
          <CircleX size={14} />
        </button>
      )}
      {artifact && isTerminal(job.status) && (
        <a
          className="icon-btn"
          title={t("Download {name}", { name: artifact.name })}
          href={`${artifact.url}?download=1`}
          onClick={(event) => event.stopPropagation()}
        >
          <Download size={14} />
        </a>
      )}
    </div>
  );
}

interface DownloadRowProps {
  op: DependencyOperation;
  dependencies: DependencyTool[];
  onPause: () => void;
  onResume: () => void;
  onCancel: () => void;
}

function DownloadRow({ op, dependencies, onPause, onResume, onCancel }: DownloadRowProps) {
  const { t } = useWorkspace();
  const dep = dependencies.find((item) => item.id === op.tool);
  const label = dep?.label || op.tool;
  const parts = (op.parts || [])
    .map((part) => {
      const cfg = dep?.parts[part as "runtime" | "models"];
      return cfg?.label || part;
    })
    .join(" + ");
  const paused = op.status === "paused";
  const queued = op.status === "queued";
  const removing = op.kind === "remove";
  const progress = Math.max(0, Math.min(100, op.progress || 0));
  return (
    <div className="queue-item download-item">
      <span className="qi-icon">
        <Download size={16} />
      </span>
      <div className="qi-main">
        <div className="qi-title">{label}</div>
        <div className="qi-sub">
          {parts} ·{" "}
          {removing
            ? t("removal")
            : queued
              ? t("In queue")
              : paused
                ? t("Paused")
                : t("Downloading")}
          {op.error ? ` · ${op.error}` : ""}
        </div>
        {!queued && !removing && (
          <div className="dep-progress-bar download-progress">
            <span style={{ width: `${Math.max(4, progress)}%` }} />
          </div>
        )}
      </div>
      {(!queued || paused) && !removing && (
        <button
          type="button"
          className="icon-btn"
          title={paused ? t("Resume") : t("Pause")}
          onClick={paused ? onResume : onPause}
        >
          {paused ? <Play size={14} /> : <Pause size={14} />}
        </button>
      )}
      <button type="button" className="icon-btn" title={t("Cancel")} onClick={onCancel}>
        <CircleX size={14} />
      </button>
    </div>
  );
}

/** Compact workspace label for the topbar (folder name + "…"). */
function workspaceLabel(
  path: string | null | undefined,
  jobName: string | null | undefined,
  t: (key: string) => string
): string {
  if (jobName) return `workspace · ${jobName}`;
  if (!path) return t("local generation");
  const parts = path.split("/").filter(Boolean);
  const name = parts[parts.length - 1];
  if (!name || name === "/") return t("local generation");
  return `workspace · ${name}`;
}
