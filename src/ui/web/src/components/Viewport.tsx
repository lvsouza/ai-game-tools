import { useEffect, useMemo, useRef, useState } from "react";
import { useJobDetail } from "../hooks/useJobDetail";
import { useWorkspace } from "../state/store";
import { formatDateTime } from "../api/client";
import { iconFor } from "./ToolRail";
import { useArtifactActions, type ArtifactAction } from "./ArtifactViews";
import { AnimationWorkspace } from "./AnimationWorkspace";
import { ArdyEditor } from "./ardy/ArdyEditor";
import { AudioEditor } from "./audio/AudioEditor";
import { useArdyStore } from "../ardy/useArdy";
import { useAudioEditor } from "../audio/useAudioEditor";
import { useOpenAudioEditor } from "../audio/useOpenAudioEditor";
import { downloadAllArdyAnimationsAndDownload } from "../ardy/downloadAll";
import { ManualRigWorkspace } from "./ManualRigWorkspace";
import {
  ChevronLeft,
  Download,
  Eye,
  FolderDown,
  Info,
  LoaderCircle,
  Menu,
  Pencil,
  Sparkles,
} from "lucide-react";
import { isTerminal, type Artifact, type JobSnapshot } from "../types";
import { assetName, canvasArtifacts, jobTitle, pickArtifact } from "../tools/shared";
import { JobDetailsPopover } from "./JobDetailsPopover";
import { ElapsedTime } from "./ElapsedTime";
import { CanvasWorkbench } from "./canvas/CanvasWorkbench";
import { LiveImagePreview } from "./canvas/LiveImagePreview";
import { AssetLoadingStage } from "./canvas/LoadingStage";
import { buildLoadingInputs } from "./canvas/jobContext";

/**
 * The central viewport is the main work area: full-bleed dark background,
 * tool-specific content and clear states (empty, processing, ready).
 */
export function Viewport() {
  const { toolId, selectedJobId, selectedAssetKey, selectJob, config, getFile, jobs, t } =
    useWorkspace();
  const ardy = useArdyStore();
  const audioEditor = useAudioEditor();
  const { job, missing: jobMissing } = useJobDetail(selectedJobId);
  const visible = useMemo(() => (job ? canvasArtifacts(job) : []), [job]);
  const selectedArtifact = useMemo(
    () => pickArtifact(job, selectedAssetKey, visible),
    [job, selectedAssetKey, visible]
  );
  const tool = config?.tools?.[toolId || ""] || null;
  const viewedTool = config?.tools?.[job?.tool || ""] || tool;
  const Icon = iconFor(toolId || "", tool?.ui?.icon);
  const clientToolActive = tool?.ui?.client === true;
  const loadingInputs = useMemo(
    () => (job ? buildLoadingInputs(job, config, jobs, getFile) : {}),
    [job, config, jobs, getFile]
  );
  const liveImageLoading = Boolean(
    job &&
      !isTerminal(job.status) &&
      visible.length === 0 &&
      (job.tool === "image.create" || job.tool === "image.edit")
  );

  if (toolId === "rig.manual" && !selectedJobId) {
    return <ManualRigWorkspace />;
  }

  if (toolId === "animation.create" && !selectedJobId) {
    return <AnimationWorkspace />;
  }

  if (
    toolId === "animation.ardy" &&
    ardy.hydrated &&
    ardy.viewMode === "editor" &&
    ardy.editorOpen &&
    (!selectedJobId || ardy.editorJobId === selectedJobId)
  ) {
    return <ArdyEditor />;
  }

  if (toolId === "audio.editor" && audioEditor.open && !selectedJobId) {
    return <AudioEditor />;
  }

  return (
    <section className="viewport">
      {job && clientToolActive && (
        <button
          type="button"
          className="viewport-back-studio"
          onClick={() => selectJob(null)}
        >
          <ChevronLeft size={14} />
          {t("Back to {tool}", { tool: tool?.label || t("the studio") })}
        </button>
      )}

      {!selectedJobId && (
        <div className="viewport-empty">
          <span className="ve-icon">
            <Icon size={26} />
          </span>
          <h2>{tool?.label || t("Studio")}</h2>
          <p>{t(emptyHint(toolId))}</p>
          <span className="ve-hint-icon">
            <Sparkles size={18} />
          </span>
        </div>
      )}

      {selectedJobId && !job && jobMissing && (
        <div className="viewport-error">
          <div className="error-details-head">
            <div>
              <span className="eyebrow">{t("Job not found")}</span>
              <h2>{t("This job no longer exists")}</h2>
            </div>
          </div>
          <div className="error-banner">
            <span>{t("Job {id} was not found in the backend.", { id: selectedJobId })}</span>
          </div>
          <div className="details-actions">
            <button type="button" className="btn subtle small" onClick={() => selectJob(null)}>
              {t("Clear selection")}
            </button>
          </div>
        </div>
      )}

      {selectedJobId && !job && !jobMissing && (
        <div className="viewport-busy">
          <span className="spinner large" />
          <p style={{ fontWeight: 600 }}>{t("Loading job…")}</p>
        </div>
      )}

      {job && visible.length > 0 && <CanvasWorkbench job={job} artifact={selectedArtifact} />}

      {job && liveImageLoading && (
        <LiveImagePreview key={job.id} job={job} inputs={loadingInputs} />
      )}

      {job && !isTerminal(job.status) && visible.length === 0 && !liveImageLoading && (
        <div className="canvas-loading-host">
          <AssetLoadingStage
            toolId={job.tool}
            label={viewedTool?.label || job.label || job.tool}
            message={job.status === "queued" ? t("Waiting in queue") : t("Generating…")}
            status={job.status === "queued" ? "queued" : "running"}
            inputs={loadingInputs}
            started={job.started}
            progress={job.progress}
          />
          <p className="canvas-loading-note">
            {t("job {id} — you can use other tools meanwhile", { id: job.id })}
          </p>
        </div>
      )}

      {job && !isTerminal(job.status) && visible.length > 0 && (
        <div className="canvas-partial-status" role="status" aria-live="polite">
          <span className="spinner" />
          <span>
            {job.status === "queued"
              ? t("Waiting in queue")
              : t("Generating remaining variations…")}
          </span>
          {job.started && <ElapsedTime started={job.started} />}
        </div>
      )}

      {job && isTerminal(job.status) && job.status === "error" && visible.length === 0 && (
        <JobStatusPanel
          job={job}
          eyebrow={t("Job with error")}
          tone="error"
          message={job.error || t("The process finished with an error.")}
        />
      )}

      {job && isTerminal(job.status) && (job.status === "canceled" || job.status === "interrupted") && visible.length === 0 && (
        <JobStatusPanel
          job={job}
          eyebrow={job.status === "canceled" ? t("Job canceled") : t("Job interrupted")}
          tone="status"
          message={
            job.error ||
            (job.status === "canceled"
              ? t("The job was canceled before generating artifacts.")
              : t("The job was interrupted before finishing."))
          }
        />
      )}

      {job && isTerminal(job.status) && job.status === "done" && visible.length === 0 && (
        <JobStatusPanel
          job={job}
          eyebrow={t("No artifacts")}
          tone="status"
          message={t("The job finished, but no file was published. Check the details and the log.")}
        />
      )}

      {job && isTerminal(job.status) && job.status !== "done" && visible.length > 0 && (
        <div
          className={`canvas-partial-status${job.status === "error" ? " is-error" : ""}`}
          role="status"
        >
          <span>
            {job.error ||
              (job.status === "canceled"
                ? t("The job was canceled; showing the results generated so far.")
                : t("The job was interrupted; showing the results generated so far."))}
          </span>
        </div>
      )}

      {job && (isTerminal(job.status) || visible.length > 0) && (
        <FloatingActions job={job} selectedArtifact={selectedArtifact} />
      )}
    </section>
  );
}

function JobStatusPanel({
  job,
  eyebrow,
  tone,
  message,
}: {
  job: JobSnapshot;
  eyebrow: string;
  tone: "error" | "status";
  message: string;
}) {
  const { t } = useWorkspace();
  const logLines = job.log
    .filter((entry) => !entry.progress)
    .slice(-12)
    .map((entry) => entry.text);

  return (
    <div className="viewport-error">
      <div className="error-details-head">
        <div>
          <span className="eyebrow">{eyebrow}</span>
          <h2>{jobTitle({ title: job.title, label: job.label, tool: job.tool })}</h2>
        </div>
      </div>

      <div className={tone === "error" ? "error-banner" : "status-banner"}>
        <span>{message}</span>
      </div>

      <div className="details-rows error-details-rows">
        <div className="detail-row">
          <span className="dr-label">Job</span>
          <span className="dr-value">{job.id}</span>
        </div>
        <div className="detail-row">
          <span className="dr-label">{t("Tool")}</span>
          <span className="dr-value">{job.tool}</span>
        </div>
        <div className="detail-row">
          <span className="dr-label">{t("Created")}</span>
          <span className="dr-value">{formatDateTime(job.created)}</span>
        </div>
        {job.finished && (
          <div className="detail-row">
            <span className="dr-label">{t("Finished")}</span>
            <span className="dr-value">{formatDateTime(job.finished)}</span>
          </div>
        )}
        {job.returncode !== null && (
          <div className="detail-row">
            <span className="dr-label">{t("Code")}</span>
            <span className="dr-value">{job.returncode}</span>
          </div>
        )}
      </div>

      {logLines.length > 0 && (
        <div className="error-log">
          <span className="section-title">{t("Last log lines")}</span>
          <pre>{logLines.join("\n")}</pre>
        </div>
      )}
    </div>
  );
}

function emptyHint(toolId: string | null): string {
  switch (toolId) {
    case "image.create":
      return "Describe the image and click Generate. Then send the result to Edit image or Image to 3D right from the action bar.";
    case "image.edit":
      return "Upload the original image (generate one in Create image and use \"Edit this image\"), describe the edit and compare before/after here.";
    case "model3d.create":
      return "Upload an image of the object (or generate one in Create image and use \"Image to 3D\") and inspect the model here. This mode does not preserve shape/state.";
    case "model3d.shape":
      return "Generate the shape from an image. With \"Generate texture now\" off, the mesh and state.pt are saved for texturing later.";
    case "model3d.texture":
      return "Choose a finished shape or upload a mesh and a reference to generate new textures. You can rig the result afterwards.";
    case "rig.create":
      return "Upload a .glb/.gltf/.obj/.fbx mesh — generate one in Image to 3D and use \"Rig this mesh\". The rigged model appears here.";
    case "audio.speak":
      return "Write the text, choose the voice and click Generate to listen here with the waveform. The speech can become a music reference.";
    case "audio.music":
      return "Describe the music (and the lyrics, if you want) — use a speech or effect as a music reference to guide the style.";
    case "audio.effect":
      return "Describe the sound effect and click Generate — the result can become a music reference.";
    case "audio.editor":
      return "Upload an audio file (or use one from the canvas), click \"Open editor\" and trim, cut, adjust volume and equalize it. Render creates a new job in the queue.";
    case "animation.ardy":
      return "Upload a rigged model and click \"Open editor\" to create animation tabs with prompts, constraints and timeline editing.";
    default:
      return "Configure the tool on the left and click Generate.";
  }
}

/** Floating action bar over the viewport: contextual chains + download + details. */
function FloatingActions({
  job,
  selectedArtifact,
}: {
  job: JobSnapshot;
  selectedArtifact: Artifact | null;
}) {
  const { openLightbox, toast, t } = useWorkspace();
  const { openArtifact: openAudioEditor } = useOpenAudioEditor();
  const artifacts = canvasArtifacts(job);
  const primary =
    selectedArtifact ||
    artifacts.find((item) => item.primary) ||
    artifacts[0] ||
    null;
  const actions = useArtifactActions(primary || null, job.tool, job);
  const [menuOpen, setMenuOpen] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [downloadingAll, setDownloadingAll] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const detailsRef = useRef<HTMLDivElement | null>(null);
  const isArdyEditorJob =
    job.tool === "animation.ardy" &&
    Boolean(job.ardy_editor || (job.variation_count || 0) > 0);
  const canDownloadAll =
    isArdyEditorJob &&
    artifacts.length > 0 &&
    isTerminal(job.status);

  useEffect(() => {
    setMenuOpen(false);
    setDetailsOpen(false);
  }, [job.id, primary?.url]);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  useEffect(() => {
    if (!detailsOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (detailsRef.current && !detailsRef.current.contains(event.target as Node)) {
        setDetailsOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDetailsOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [detailsOpen]);

  const visibleActions: ArtifactAction[] = actions.length > 2 ? actions.slice(0, 2) : actions;
  const overflowActions: ArtifactAction[] = actions.length > 2 ? actions.slice(2) : [];

  const handleDownloadAll = async () => {
    if (downloadingAll || !canDownloadAll) return;
    setDownloadingAll(true);
    try {
      await downloadAllArdyAnimationsAndDownload(job.id);
      toast(t("All animations downloaded."), "ok");
    } catch (error) {
      toast(
        t(error instanceof Error ? error.message : String(error)),
        "error"
      );
    } finally {
      setDownloadingAll(false);
    }
  };

  return (
    <div className="viewport-actions">
      {visibleActions.map((action) => {
        const Icon = action.icon;
        return (
          <button
            key={action.id}
            type="button"
            className="va-chain"
            title={action.label}
            onClick={action.run}
          >
            <Icon size={14} />
            <span>{action.label}</span>
          </button>
        );
      })}
      {overflowActions.length > 0 && (
        <div className="va-more-wrap" ref={menuRef}>
          <button
            type="button"
            className="icon-btn va-more"
            title={t("More actions")}
            aria-label={t("More actions")}
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <Menu size={16} />
          </button>
          {menuOpen && (
            <div className="va-menu" role="menu">
              {overflowActions.map((action) => {
                const Icon = action.icon;
                return (
                  <button
                    key={action.id}
                    type="button"
                    role="menuitem"
                    className="va-menu-item"
                    title={action.label}
                    onClick={() => {
                      setMenuOpen(false);
                      action.run();
                    }}
                  >
                    <Icon size={14} />
                    <span>{action.label}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}
      {primary && primary.type === "image" && (
        <button type="button" className="icon-btn" title={t("View enlarged")} onClick={() => openLightbox(primary.url, assetName(primary))}>
          <Eye size={15} />
        </button>
      )}
      {isArdyEditorJob && artifacts.length > 0 && (
        <button
          type="button"
          className="icon-btn"
          onClick={() => void handleDownloadAll()}
          disabled={!canDownloadAll || downloadingAll}
          title={
            canDownloadAll
              ? t("Download all")
              : t("Wait for the ARDY job to finish before downloading all animations.")
          }
          aria-label={t("Download all")}
        >
          {downloadingAll ? (
            <LoaderCircle size={15} className="spinner" />
          ) : (
            <FolderDown size={15} />
          )}
        </button>
      )}
      {primary && primary.type === "audio" && (
        <button
          type="button"
          className="icon-btn"
          title={t("Edit audio")}
          aria-label={t("Edit audio")}
          onClick={() => void openAudioEditor(primary, job)}
        >
          <Pencil size={15} />
        </button>
      )}
      {primary && (
        <a className="icon-btn" href={`${primary.url}?download=1`} download title={t("Download {name}", { name: primary.name })}>
          <Download size={15} />
        </a>
      )}
      <div className="va-details-wrap" ref={detailsRef}>
        <button
          type="button"
          className={`icon-btn${detailsOpen ? " active" : ""}`}
          title={t("Asset details")}
          aria-label={t("Asset details")}
          aria-haspopup="dialog"
          aria-expanded={detailsOpen}
          onClick={() => setDetailsOpen((open) => !open)}
        >
          <Info size={15} />
        </button>
        {detailsOpen && (
          <JobDetailsPopover job={job} artifact={primary} onClose={() => setDetailsOpen(false)} />
        )}
      </div>
    </div>
  );
}
