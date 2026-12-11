import { useEffect, useState, type ReactNode } from "react";
import { useJobDetail } from "../hooks/useJobDetail";
import { useWorkspace } from "../state/store";
import { api, elapsedSeconds, formatDateTime, formatSize } from "../api/client";
import { JobStatusBadge } from "./JobStatusBadge";
import { AudioPlayer } from "./AudioPlayer";
import { ImageArtifact } from "./ImageViewer";
import { LazyModel3DViewer } from "./Model3DViewerLazy";
import { Collapsible } from "./AdvancedSettings";
import { IconFile, IconSparkles, IconAlert, IconDownload, IconRefresh } from "./icons";
import { isTerminal, type Artifact, type JobSnapshot, type ToolConfig } from "../types";

interface ResultPanelProps {
  tool: ToolConfig;
  /** Overrides default artifact rendering for this tool. */
  renderArtifacts?: (artifacts: Artifact[], job: JobSnapshot) => ReactNode;
}

/** Integrated result area for the selected job of this tool. */
export function ResultPanel({ tool, renderArtifacts }: ResultPanelProps) {
  const { selectedJobId, selectJob, toast, setValue, refreshJobs } = useWorkspace();
  const job = useJobDetail(selectedJobId);
  const [, setTick] = useState(0);

  // Ticker so the elapsed time of a running job updates live.
  useEffect(() => {
    if (!job || isTerminal(job.status)) return;
    const timer = window.setInterval(() => setTick((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [job]);

  const active = job && !isTerminal(job.status);

  const restoreParams = () => {
    if (!job?.values) return;
    for (const field of tool.fields || []) {
      const value = job.values[field.name];
      if (value !== undefined) setValue(tool.id, field.name, value);
    }
    toast("Parâmetros restaurados para o formulário.", "ok");
  };

  return (
    <section className="result-panel">
      <header className="result-head">
        <span className="section-title">Resultado</span>
        {job && <JobStatusBadge status={job.status} queuePosition={job.queue_position} />}
        <span className="spacer" />
        {job && (
          <button type="button" className="btn ghost small" onClick={() => selectJob(null)}>
            fechar
          </button>
        )}
      </header>
      <div className="result-body">
        {!job && !selectedJobId && (
          <div className="empty-state">
            <IconSparkles size={34} />
            <p style={{ fontWeight: 600, color: "var(--text-2)" }}>Nada gerado ainda</p>
            <p style={{ fontSize: 12.5, maxWidth: 300 }}>
              Configure o que quer produzir à esquerda e clique em <b>Gerar</b>. O resultado aparece
              aqui — e você pode continuar trabalhando enquanto ele processa.
            </p>
          </div>
        )}

        {job && active && (
          <div className="result-loading">
            <span className="spinner large" style={{ color: "var(--accent-2)" }} />
            <p style={{ fontWeight: 600 }}>{statusLabelRunning(job.status)}</p>
            <div className="result-progress" style={{ width: "70%" }} />
            <p className="muted" style={{ fontSize: 12 }}>
              {elapsedLabel(job)} · você pode navegar e usar outras ferramentas enquanto isso
            </p>
          </div>
        )}

        {job?.error && (
          <div className="error-banner">
            <IconAlert size={16} style={{ marginTop: 2, flex: "none" }} />
            <span>{job.error}</span>
          </div>
        )}

        {job && job.artifacts.length > 0 && (
          renderArtifacts ? (
            renderArtifacts(job.artifacts, job)
          ) : (
            <DefaultArtifacts artifacts={job.artifacts} />
          )
        )}

        {job && isTerminal(job.status) && job.artifacts.length === 0 && !job.error && (
          <div className="empty-state">
            <IconFile size={26} />
            <p className="muted">Nenhum arquivo gerado. Veja o log abaixo.</p>
          </div>
        )}

        {job && (
          <>
            <div className="result-meta">
              <span>job {job.id}</span>
              <span>criado {formatDateTime(job.created)}</span>
              {job.finished && <span>concluído {formatDateTime(job.finished)}</span>}
              {elapsedSeconds(job.started, job.finished) !== null && (
                <span>
                  duração {elapsedSeconds(job.started, job.finished)}s
                </span>
              )}
              {job.returncode !== null && <span>código {job.returncode}</span>}
              {job.outputs_dir && (
                <span
                  style={{ width: "100%", overflowWrap: "anywhere" }}
                  title={job.outputs_dir}
                >
                  saídas {job.outputs_dir}
                </span>
              )}
            </div>

            <Collapsible title="Log do processo" badge={<span className="muted">({job.log.length} linhas)</span>}>
              <div className="log-view">
                {job.log.length === 0
                  ? "sem saída"
                  : job.log.map((entry) => (
                      <span key={entry.n} className={entry.stream === "stderr" ? "err" : ""}>
                        {entry.text}
                        {"\n"}
                      </span>
                    ))}
              </div>
            </Collapsible>

            {job.values && Object.keys(job.values).length > 0 && (
              <Collapsible title="Parâmetros deste job">
                <div className="log-view">
                  {Object.entries(job.values).map(([key, value]) => (
                    <div key={key}>
                      <b style={{ color: "var(--text)" }}>{key}</b>
                      {" = "}
                      {String(value)}
                    </div>
                  ))}
                  {job.advanced && (
                    <div>
                      <b style={{ color: "var(--text)" }}>advanced</b> = {job.advanced}
                    </div>
                  )}
                </div>
                <button type="button" className="btn subtle small" onClick={restoreParams}>
                  <IconRefresh size={14} /> Restaurar parâmetros no formulário
                </button>
              </Collapsible>
            )}

            {!isTerminal(job.status) && (
              <button
                type="button"
                className="btn subtle small"
                onClick={async () => {
                  try {
                    await api.cancelJob(job.id);
                    toast("Cancelamento solicitado.", "info");
                    void refreshJobs();
                  } catch (error) {
                    toast(error instanceof Error ? error.message : String(error), "error");
                  }
                }}
              >
                Cancelar job
              </button>
            )}
          </>
        )}

        {selectedJobId && !job && (
          <div className="result-loading">
            <span className="spinner" style={{ color: "var(--text-3)" }} />
            <p className="muted" style={{ fontSize: 12.5 }}>
              Carregando job…
            </p>
          </div>
        )}
      </div>
    </section>
  );
}

function statusLabelRunning(status: string): string {
  if (status === "queued") return "Aguardando na fila";
  return "Executando";
}

function elapsedLabel(job: { status: string; started: string | null }): string {
  const seconds = elapsedSeconds(job.started, null);
  return seconds !== null ? `${seconds}s decorridos` : "iniciando";
}

function DefaultArtifacts({ artifacts }: { artifacts: Artifact[] }) {
  return (
    <div className="audio-list">
      {artifacts.map((artifact) => {
        if (artifact.type === "audio") return <AudioPlayer key={artifact.url} artifact={artifact} />;
        if (artifact.type === "image") return <ImageArtifact key={artifact.url} artifact={artifact} />;
        if (artifact.type === "model") {
          return (
            <div key={artifact.url} className="audio-list">
              <LazyModel3DViewer url={artifact.url} name={artifact.name} />
              <a className="btn subtle small" href={`${artifact.url}?download=1`}>
                <IconDownload size={14} /> Baixar {artifact.name} ({formatSize(artifact.size)})
              </a>
            </div>
          );
        }
        return (
          <a
            key={artifact.url}
            className="btn subtle small"
            href={`${artifact.url}?download=1`}
            style={{ alignSelf: "flex-start" }}
          >
            <IconDownload size={14} /> {artifact.name} ({formatSize(artifact.size)})
          </a>
        );
      })}
    </div>
  );
}
