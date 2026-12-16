import { useMemo, useState } from "react";
import { api, elapsedSeconds, formatDateTime, formatSize } from "../api/client";
import { assetName, pickArtifact, jobTitle, isInternalArtifact } from "../tools/shared";
import { useWorkspace, useTool } from "../state/store";
import { JobStatusBadge } from "./JobStatusBadge";
import { useArtifactActions } from "./ArtifactViews";
import { ArtifactThumb } from "./AssetThumb";
import { LazyModel3DViewer } from "./Model3DViewerLazy";
import { IconCube, IconDownload, IconFile, IconRefresh, IconX } from "./icons";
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

function formatFieldValue(field: ToolField, value: unknown): string {
  if (field.type === "checkbox") return value === true ? "Sim" : "Não";
  if (field.type === "select") {
    const raw = String(value);
    return field.optionLabels?.[raw] || raw;
  }
  if (Array.isArray(value)) return value.map((item) => String(item)).join(", ");
  if (typeof value === "object" && value !== null) return JSON.stringify(value, null, 2);
  return String(value);
}

function formatRawValue(value: unknown): string {
  if (typeof value === "boolean") return value ? "Sim" : "Não";
  if (Array.isArray(value)) return value.map((item) => String(item)).join(", ");
  if (typeof value === "object" && value !== null) return JSON.stringify(value, null, 2);
  return String(value);
}

/** Conteúdo completo de detalhes do job (usado no popover da barra inferior). */
export function JobDetailsPopover({ job, artifact, onClose }: JobDetailsPopoverProps) {
  const { selectJob, refreshJobs, toast, setValue, setFile, setToolId } = useWorkspace();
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
      const restoredFiles = new Map<string, FileMeta | null>();
      for (const field of tool.fields || []) {
        if (field.type !== "file") continue;
        const raw = job.values[field.name];
        if (typeof raw !== "string" || !raw.trim()) {
          restoredFiles.set(field.name, null);
          continue;
        }
        const url = `/api/jobs/${encodeURIComponent(job.id)}/inputs/${encodeURIComponent(field.name)}`;
        const response = await fetch(url);
        if (!response.ok) {
          throw new Error(
            `falha ao carregar ${field.label || field.name} (HTTP ${response.status})`
          );
        }
        const blob = await response.blob();
        const rawName = raw.split("/").pop() || field.name;
        const filename = rawName.replace(/^[0-9a-f]{32}-/i, "") || rawName;
        const upload = await api.upload(blob, filename);
        restoredFiles.set(field.name, {
          path: upload.path,
          name: upload.name,
          size: upload.size,
          blobUrl: URL.createObjectURL(blob),
        });
      }
      for (const field of tool.fields || []) {
        if (field.type === "file") {
          setFile(tool.id, field.name, restoredFiles.get(field.name) ?? null);
          continue;
        }
        const value = job.values[field.name];
        if (value !== undefined) setValue(tool.id, field.name, value);
        else if (field.type === "checkbox") setValue(tool.id, field.name, field.default === true);
        else if (field.default !== undefined) setValue(tool.id, field.name, field.default);
        else setValue(tool.id, field.name, "");
      }
      setToolId(tool.id);
      toast("Parâmetros restaurados no formulário.", "ok");
      onClose();
    } catch (error) {
      toast(
        `Falha ao restaurar parâmetros: ${error instanceof Error ? error.message : error}`,
        "error"
      );
    } finally {
      setRestoring(false);
    }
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

  return (
    <div className="va-details-popover" role="dialog" aria-label="Detalhes do asset">
      <div className="details-head">
        <div className="details-head-title">
          <JobStatusBadge status={job.status} queuePosition={job.queue_position} />
          <strong>{jobTitle({ title: job.title, label: job.label, tool: job.tool })}</strong>
        </div>
        <button type="button" className="icon-btn" title="Fechar detalhes" onClick={onClose}>
          <IconX size={14} />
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

      <div className="details-rows">
        {artifact?.title && <DetailRow label="Nome do asset" value={artifact.title} />}
        <DetailRow label="Arquivo" value={artifact ? artifact.name : "—"} />
        {artifact?.path && <DetailRow label="Path" value={artifact.path} />}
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

      {usedFields.length > 0 && (
        <div className="details-inputs">
          <span className="section-title">Entradas / Prompt</span>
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
          <span className="section-title">Outros parâmetros</span>
          <div className="details-extra-list">
            {extraValues.map(([key, value]) => (
              <div key={key} className="details-extra-row">
                <b>{key}</b>
                <pre>{formatRawValue(value)}</pre>
              </div>
            ))}
          </div>
        </div>
      )}

      {job.advanced && (
        <div className="details-params">
          <span className="section-title">Parâmetros avançados</span>
          <pre className="details-code">{job.advanced}</pre>
        </div>
      )}

      {job.command && job.command.length > 0 && (
        <details className="details-raw">
          <summary>Comando executado</summary>
          <pre className="details-code">{job.command.join(" ")}</pre>
        </details>
      )}

      {internalArtifacts.length > 0 && (
        <div className="details-internal">
          <span className="section-title">Arquivos internos</span>
          <div className="details-internal-list">
            {internalArtifacts.map((item) => (
              <a
                key={item.url}
                className="details-internal-item"
                href={`${item.url}?download=1`}
                title={`Baixar ${item.name}`}
              >
                <IconFile size={14} />
                <span className="details-internal-name">{item.name}</span>
                <span className="muted">{formatSize(item.size)}</span>
                <IconDownload size={13} />
              </a>
            ))}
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
          <button
            type="button"
            className="btn subtle small"
            onClick={() => void restoreParams()}
            disabled={restoring}
          >
            <IconRefresh size={14} /> {restoring ? "Restaurando…" : "Restaurar parâmetros"}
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
  const { jobs } = useWorkspace();
  const label = field.label || field.name;

  if (field.type === "file") {
    const path = String(value);
    const url = `/api/jobs/${encodeURIComponent(jobId)}/inputs/${encodeURIComponent(field.name)}`;
    const kind = fileKind(field, path);
    return (
      <div className="details-input">
        <span className="details-input-label">{label}</span>
        {kind !== "file" && (
          <div className={`details-input-preview ${kind}`}>
            {kind === "image" && <img src={url} alt={label} loading="lazy" draggable={false} />}
            {kind === "audio" && <audio controls preload="metadata" src={url} />}
            {kind === "model" && <LazyModel3DViewer url={url} name={path.split("/").pop() || label} chromeless />}
          </div>
        )}
        <div className="details-input-file">
          {kind === "file" && <IconFile size={15} />}
          <code className="details-input-path">{path}</code>
        </div>
      </div>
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
          title={ref ? "Abrir job referenciado" : refId}
        >
          <span className="details-input-job-thumb">
            {refArtifact ? (
              <ArtifactThumb artifact={refArtifact} thumbnailUrl={ref?.thumbnail_url} iconSize={16} />
            ) : (
              <IconCube size={16} />
            )}
          </span>
          <span className="details-input-job-info">
            <strong>{ref ? jobTitle({ title: ref.title, label: ref.label, tool: ref.tool }) : refId}</strong>
            <span>{ref ? `${ref.tool} · ${ref.id}` : "job não encontrado"}</span>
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
      <span className="details-input-value">{formatFieldValue(field, value)}</span>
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
