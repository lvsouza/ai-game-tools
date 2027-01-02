import { useMemo, useState } from "react";
import { api, elapsedSeconds, formatDateTime, formatSize } from "../api/client";
import { assetName, pickArtifact, jobTitle, isInternalArtifact } from "../tools/shared";
import { useWorkspace, useTool } from "../state/store";
import { JobStatusBadge } from "./JobStatusBadge";
import { JobProgressBar } from "./JobProgressBar";
import { useArtifactActions } from "./ArtifactViews";
import { ArtifactThumb } from "./AssetThumb";
import { ElapsedTime } from "./ElapsedTime";
import { LazyModel3DViewer } from "./Model3DViewerLazy";
import { Box, CircleX, Download, File, RefreshCw, X } from "lucide-react";
import { jobInputUrl, restoreJobFileField } from "../utils/jobFiles";
import type { Artifact, FileMeta, JobSnapshot, ToolField } from "../types";

interface JobDetailsPopoverProps {
  job: JobSnapshot;
  artifact: Artifact | null;
  onClose: () => void;
}

function isTerminalStatus(status: string): boolean {
  return ["done", "error", "canceled", "interrupted"].includes(status);
}

function hasValue(field: ToolField, value: unknown): boolean {
  if (field.type === "checkbox") return typeof value === "boolean";
  if (value === undefined || value === null || value === "") return false;
  if (Array.isArray(value)) return value.length > 0;
  return true;
}

function fileKind(field: ToolField, path: string): "image" | "audio" | "model" | "file" {
  const accept = String(field.accept || "").toLowerCase();
  const ext = path.split(".").pop()?.toLowerCase() || "";
  if (accept.includes("image/") || ["png", "jpg", "jpeg", "gif", "webp", "avif", "bmp"].includes(ext)) {
    return "image";
  }
  if (accept.includes("audio/") || ["wav", "mp3", "flac", "opus", "aac", "ogg", "m4a"].includes(ext)) {
    return "audio";
  }
  if (["glb", "gltf", "fbx", "obj"].includes(ext)) return "model";
  return "file";
}

function formatFieldValue(
  field: ToolField,
  value: unknown,
  t: (key: string) => string
): string {
  if (field.type === "checkbox") return value === true ? t("Yes") : t("No");
  if (field.type === "select") {
    const raw = String(value);
    return field.optionLabels?.[raw] || raw;
  }
  if (Array.isArray(value)) return value.map((item) => String(item)).join(", ");
  if (typeof value === "object" && value !== null) return JSON.stringify(value, null, 2);
  return String(value);
}

function formatRawValue(
  value: unknown,
  t: (key: string) => string
): string {
  if (typeof value === "boolean") return value ? t("Yes") : t("No");
  if (Array.isArray(value)) return value.map((item) => String(item)).join(", ");
  if (typeof value === "object" && value !== null) return JSON.stringify(value, null, 2);
  return String(value);
}

/** Full job details content (used in the bottom bar popover). */
export function JobDetailsPopover({ job, artifact, onClose }: JobDetailsPopoverProps) {
  const { selectJob, refreshJobs, toast, setValue, setFiles, setToolId, t } = useWorkspace();
  const tool = useTool(job.tool);
  const [restoring, setRestoring] = useState(false);
  const actions = useArtifactActions(artifact, job.tool, job);
  const fields = useMemo(() => tool?.fields || [], [tool]);
  const knownNames = useMemo(() => new Set(fields.map((field) => field.name)), [fields]);
  const values = job.values || {};
  const usedFields = fields.filter((field) => hasValue(field, values[field.name]));
  const extraValues = Object.entries(values).filter(
    ([key, value]) =>
      !knownNames.has(key) &&
      value !== undefined &&
      value !== null &&
      value !== "" &&
      !(Array.isArray(value) && value.length === 0)
  );
  const duration = elapsedSeconds(job.started, job.finished);
  const internalArtifacts = useMemo(
    () => (job.artifacts || []).filter(isInternalArtifact),
    [job.artifacts]
  );

  const restoreParams = async () => {
    if (!job.values || !tool || restoring) return;
    setRestoring(true);
    try {
      const restoredFiles = new Map<string, FileMeta[]>();
      for (const field of tool.fields || []) {
        if (field.type !== "file") continue;
        const restored = await restoreJobFileField(job.id, field.name, job.values[field.name]);
        if (restored.length > 0) restoredFiles.set(field.name, restored);
      }
      for (const field of tool.fields || []) {
        if (field.type === "file") {
          setFiles(tool.id, field.name, restoredFiles.get(field.name) ?? []);
          continue;
        }
        const value = job.values[field.name];
        if (value !== undefined) setValue(tool.id, field.name, value);
        else if (field.type === "checkbox") setValue(tool.id, field.name, field.default === true);
        else if (field.default !== undefined) setValue(tool.id, field.name, field.default);
        else setValue(tool.id, field.name, "");
      }
      setToolId(tool.id);
      toast(t("Parameters restored in the form."), "ok");
      onClose();
    } catch (error) {
      toast(
        t("Failed to restore parameters: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    } finally {
      setRestoring(false);
    }
  };

  const cancelJob = async () => {
    try {
      await api.cancelJob(job.id);
      toast(t("Cancellation requested."), "info");
      void refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  };

  return (
    <div className="va-details-popover" role="dialog" aria-label={t("Asset details")}>
      <div className="details-head">
        <div className="details-head-title">
          <JobStatusBadge status={job.status} queuePosition={job.queue_position} started={job.started} />
          <strong>{jobTitle({ title: job.title, label: job.label, tool: job.tool })}</strong>
        </div>
        <button type="button" className="icon-btn" title={t("Close details")} onClick={onClose}>
          <X size={14} />
        </button>
      </div>

      {artifact?.type === "image" && (
        <a className="details-preview" href={artifact.url} target="_blank" rel="noopener">
          <img src={artifact.url} alt={assetName(artifact)} loading="lazy" draggable={false} />
        </a>
      )}
      {artifact?.type === "model" && job.thumbnail_url && (
        <a
          className="details-preview model"
          href={artifact.url}
          target="_blank"
          rel="noopener"
          style={{ backgroundImage: `url("${job.thumbnail_url}")` }}
          aria-label={assetName(artifact)}
        />
      )}
      {job.error && <div className="error-banner"><span>{job.error}</span></div>}
      {job.progress && !isTerminalStatus(job.status) && (
        <div className="details-progress">
          <JobProgressBar progress={job.progress} />
        </div>
      )}

      <div className="details-rows">
        {artifact?.title && <DetailRow label={t("Asset name")} value={artifact.title} />}
        <DetailRow label={t("File")} value={artifact ? artifact.name : "—"} />
        {artifact?.path && <DetailRow label="Path" value={artifact.path} />}
        <DetailRow label={t("Tool")} value={tool?.label || job.tool} />
        {job.stage && <DetailRow label={t("Stage")} value={job.stage} />}
        {job.parent_job_id && <DetailRow label={t("Source")} value={job.parent_job_id} />}
        <DetailRow label={t("Created")} value={formatDateTime(job.created)} />
        {job.finished && <DetailRow label={t("Completed")} value={formatDateTime(job.finished)} />}
        {job.started && !isTerminalStatus(job.status) ? (
          <div className="detail-row">
            <span className="dr-label">{t("Duration")}</span>
            <span className="dr-value">
              <ElapsedTime started={job.started} />
            </span>
          </div>
        ) : (
          duration !== null && <DetailRow label={t("Duration")} value={`${duration}s`} />
        )}
        {artifact && <DetailRow label={t("Format")} value={artifact.mime || artifact.type} />}
        {artifact && <DetailRow label={t("Size")} value={formatSize(artifact.size)} />}
        <DetailRow label="Job" value={job.id} />
      </div>

      {usedFields.length > 0 && (
        <div className="details-inputs">
          <span className="section-title">{t("Inputs / Prompt")}</span>
          {usedFields.map((field) => {
            const value = values[field.name];
            return (
              <InputField
                key={field.name}
                jobId={job.id}
                field={field}
                value={value}
                onOpenJob={(jobId) => {
                  onClose();
                  selectJob(jobId, { switchTool: false });
                }}
              />
            );
          })}
        </div>
      )}

      {extraValues.length > 0 && (
        <div className="details-params">
          <span className="section-title">{t("Other parameters")}</span>
          <div className="details-extra-list">
            {extraValues.map(([key, value]) => (
              <div key={key} className="details-extra-row">
                <b>{key}</b>
                <pre>{formatRawValue(value, t)}</pre>
              </div>
            ))}
          </div>
        </div>
      )}

      {job.advanced && (
        <div className="details-params">
          <span className="section-title">{t("Advanced parameters")}</span>
          <pre className="details-code">{job.advanced}</pre>
        </div>
      )}

      {job.command && job.command.length > 0 && (
        <details className="details-raw">
          <summary>{t("Command executed")}</summary>
          <pre className="details-code">{job.command.join(" ")}</pre>
        </details>
      )}

      {internalArtifacts.length > 0 && (
        <div className="details-internal">
          <span className="section-title">{t("Internal files")}</span>
          <div className="details-internal-list">
            {internalArtifacts.map((item) => (
              <a
                key={item.url}
                className="details-internal-item"
                href={`${item.url}?download=1`}
                title={t("Download {name}", { name: item.name })}
              >
                <File size={14} />
                <span className="details-internal-name">{item.name}</span>
                <span className="muted">{formatSize(item.size)}</span>
                <Download size={13} />
              </a>
            ))}
          </div>
        </div>
      )}

      <div className="details-actions">
        {artifact && (
          <a className="btn subtle small" href={`${artifact.url}?download=1`}>
            <Download size={14} /> {t("Download")}
          </a>
        )}
        {tool && job.values && Object.keys(job.values).length > 0 && (
          <button
            type="button"
            className="btn subtle small"
            onClick={() => void restoreParams()}
            disabled={restoring}
          >
            <RefreshCw size={14} /> {restoring ? t("Restoring…") : t("Restore parameters")}
          </button>
        )}
        {!isTerminalStatus(job.status) && (
          <button type="button" className="btn subtle small" onClick={cancelJob}>
            <CircleX size={14} /> {t("Cancel job")}
          </button>
        )}
      </div>

      {actions.length > 0 && (
        <div className="details-chain">
          <span className="section-title">{t("Send to…")}</span>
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

function InputField({
  jobId,
  field,
  value,
  onOpenJob,
}: {
  jobId: string;
  field: ToolField;
  value: unknown;
  onOpenJob: (jobId: string) => void;
}) {
  const { jobs, t } = useWorkspace();
  const label = field.label || field.name;

  if (field.type === "file") {
    const list = Array.isArray(value) ? value : [value];
    return (
      <>
        {list.map((item, index) => {
          const path = String(item);
          const url = jobInputUrl(jobId, field.name, Array.isArray(value) ? index : undefined);
          const kind = fileKind(field, path);
          const itemLabel = Array.isArray(value) ? `${label} ${index + 1}` : label;
          return (
            <div className="details-input" key={`${field.name}-${index}`}>
              <span className="details-input-label">{itemLabel}</span>
              {kind !== "file" && (
                <div className={`details-input-preview ${kind}`}>
                  {kind === "image" && (
                    <img src={url} alt={itemLabel} loading="lazy" draggable={false} />
                  )}
                  {kind === "audio" && <audio controls preload="metadata" src={url} />}
                  {kind === "model" && (
                    <LazyModel3DViewer
                      url={url}
                      name={path.split("/").pop() || itemLabel}
                      chromeless
                    />
                  )}
                </div>
              )}
              <div className="details-input-file">
                {kind === "file" && <File size={15} />}
                <code className="details-input-path">{path}</code>
              </div>
            </div>
          );
        })}
      </>
    );
  }

  if (field.type === "job") {
    const refId = String(value);
    const ref = jobs.find((item) => item.id === refId) || null;
    const refArtifact = ref ? pickArtifact(ref, null) : null;
    const refPath =
      refArtifact?.path ||
      ref?.artifacts.find((item) => item.path)?.path ||
      null;
    return (
      <div className="details-input">
        <span className="details-input-label">{label}</span>
        <button
          type="button"
          className="details-input-job"
          onClick={() => ref && onOpenJob(ref.id)}
          disabled={!ref}
          title={ref ? t("Open referenced job") : refId}
        >
          <span className="details-input-job-thumb">
            {refArtifact ? (
              <ArtifactThumb artifact={refArtifact} thumbnailUrl={ref?.thumbnail_url} iconSize={16} />
            ) : (
              <Box size={16} />
            )}
          </span>
          <span className="details-input-job-info">
            <strong>{ref ? jobTitle({ title: ref.title, label: ref.label, tool: ref.tool }) : refId}</strong>
            <span>{ref ? `${ref.tool} · ${ref.id}` : t("job not found")}</span>
            {refPath && <code className="details-input-path">{refPath}</code>}
          </span>
        </button>
      </div>
    );
  }

  if (field.type === "textarea") {
    return (
      <div className="details-input">
        <span className="details-input-label">{label}</span>
        <pre className="details-input-text">{String(value)}</pre>
      </div>
    );
  }

  return (
    <div className="details-input">
      <span className="details-input-label">{label}</span>
      <span className="details-input-value">{formatFieldValue(field, value, t)}</span>
    </div>
  );
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="detail-row">
      <span className="dr-label">{label}</span>
      <span className="dr-value" title={value}>{value}</span>
    </div>
  );
}
