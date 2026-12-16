import { useEffect, useMemo, useRef, useState } from "react";
import { useJobDetail } from "../hooks/useJobDetail";
import { useWorkspace } from "../state/store";
import { formatDateTime } from "../api/client";
import { iconFor } from "./ToolRail";
import { useArtifactActions, type ArtifactAction } from "./ArtifactViews";
import { AnimationWorkspace } from "./AnimationWorkspace";
import { ManualRigWorkspace } from "./ManualRigWorkspace";
import {
  IconChevronLeft,
  IconDownload,
  IconEye,
  IconInfo,
  IconMenu,
  IconSparkles,
} from "./icons";
import { isTerminal, type Artifact, type JobSnapshot } from "../types";
import { assetName, jobTitle, pickArtifact, visibleArtifacts } from "../tools/shared";
import { JobDetailsPopover } from "./JobDetailsPopover";
import { CanvasWorkbench } from "./canvas/CanvasWorkbench";
import { AssetLoadingStage } from "./canvas/LoadingStage";
import { buildLoadingInputs } from "./canvas/jobContext";

/**
 * O viewport central é a área principal de trabalho: fundo escuro full-bleed,
 * conteúdo específico por ferramenta e estados claros (vazio, processando, pronto).
 */
export function Viewport() {
  const { toolId, selectedJobId, selectedAssetKey, selectJob, config, getFile, jobs } =
    useWorkspace();
  const { job, missing: jobMissing } = useJobDetail(selectedJobId);
  const visible = useMemo(() => (job ? visibleArtifacts(job) : []), [job]);
  const selectedArtifact = useMemo(
    () => pickArtifact(job, selectedAssetKey),
    [job, selectedAssetKey]
  );
  const tool = config?.tools?.[toolId || ""] || null;
  const viewedTool = config?.tools?.[job?.tool || ""] || tool;
  const Icon = iconFor(toolId || "", tool?.ui?.icon);
  const clientToolActive = tool?.ui?.client === true;
  const loadingInputs = useMemo(
    () => (job ? buildLoadingInputs(job, config, jobs, getFile) : {}),
    [job, config, jobs, getFile]
  );

  if (toolId === "rig.manual" && !selectedJobId) {
    return <ManualRigWorkspace />;
  }

  if (toolId === "animation.create" && !selectedJobId) {
    return <AnimationWorkspace />;
  }

  return (
    <section className="viewport">
      {job && clientToolActive && (
        <button
          type="button"
          className="viewport-back-studio"
          onClick={() => selectJob(null)}
        >
          <IconChevronLeft size={14} />
          Voltar para {tool?.label || "o estúdio"}
        </button>
      )}

      {!selectedJobId && (
        <div className="viewport-empty">
          <span className="ve-icon">
            <Icon size={26} />
          </span>
          <h2>{tool?.label || "Estúdio"}</h2>
          <p>{emptyHint(toolId)}</p>
          <span className="ve-hint-icon">
            <IconSparkles size={18} />
          </span>
        </div>
      )}

      {selectedJobId && !job && jobMissing && (
        <div className="viewport-error">
          <div className="error-details-head">
            <div>
              <span className="eyebrow">Job não encontrado</span>
              <h2>Este job não existe mais</h2>
            </div>
          </div>
          <div className="error-banner">
            <span>O job {selectedJobId} não foi encontrado no backend.</span>
          </div>
          <div className="details-actions">
            <button type="button" className="btn subtle small" onClick={() => selectJob(null)}>
              Limpar seleção
            </button>
          </div>
        </div>
      )}

      {selectedJobId && !job && !jobMissing && (
        <div className="viewport-busy">
          <span className="spinner large" />
          <p style={{ fontWeight: 600 }}>Carregando job…</p>
        </div>
      )}

      {job && !isTerminal(job.status) && (
        <div className="canvas-loading-host">
          <AssetLoadingStage
            toolId={job.tool}
            label={viewedTool?.label || job.label || job.tool}
            message={job.status === "queued" ? "Aguardando na fila" : "Gerando…"}
            status={job.status === "queued" ? "queued" : "running"}
            inputs={loadingInputs}
          />
          <p className="canvas-loading-note">
            job {job.id} — você pode usar outras ferramentas enquanto isso
          </p>
        </div>
      )}

      {job && isTerminal(job.status) && job.status === "error" && (
        <JobStatusPanel
          job={job}
          eyebrow="Job com erro"
          tone="error"
          message={job.error || "O processo terminou com erro."}
        />
      )}

      {job && isTerminal(job.status) && (job.status === "canceled" || job.status === "interrupted") && (
        <JobStatusPanel
          job={job}
          eyebrow={job.status === "canceled" ? "Job cancelado" : "Job interrompido"}
          tone="status"
          message={
            job.error ||
            (job.status === "canceled"
              ? "O job foi cancelado antes de gerar artefatos."
              : "O job foi interrompido antes de concluir.")
          }
        />
      )}

      {job && isTerminal(job.status) && job.status === "done" && visible.length === 0 && (
        <JobStatusPanel
          job={job}
          eyebrow="Sem artefatos"
          tone="status"
          message="O job terminou, mas nenhum arquivo foi publicado. Verifique os detalhes e o log."
        />
      )}

      {job && isTerminal(job.status) && job.status === "done" && visible.length > 0 && (
        <CanvasWorkbench job={job} artifact={selectedArtifact} />
      )}

      {job && isTerminal(job.status) && (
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
  const logLines = job.log.slice(-12).map((entry) => entry.text);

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
          <span className="dr-label">Ferramenta</span>
          <span className="dr-value">{job.tool}</span>
        </div>
        <div className="detail-row">
          <span className="dr-label">Criado</span>
          <span className="dr-value">{formatDateTime(job.created)}</span>
        </div>
        {job.finished && (
          <div className="detail-row">
            <span className="dr-label">Finalizado</span>
            <span className="dr-value">{formatDateTime(job.finished)}</span>
          </div>
        )}
        {job.returncode !== null && (
          <div className="detail-row">
            <span className="dr-label">Código</span>
            <span className="dr-value">{job.returncode}</span>
          </div>
        )}
      </div>

      {logLines.length > 0 && (
        <div className="error-log">
          <span className="section-title">Últimas linhas do log</span>
          <pre>{logLines.join("\n")}</pre>
        </div>
      )}
    </div>
  );
}

function emptyHint(toolId: string | null): string {
  switch (toolId) {
    case "image.create":
      return "Descreva a imagem e clique em Gerar. Depois envie o resultado para Editar imagem ou Imagem para 3D direto da barra de ações.";
    case "image.edit":
      return "Envie a imagem original (gere uma em Criar imagem e use \"Editar esta imagem\"), descreva a edição e compare antes/depois aqui.";
    case "model3d.create":
      return "Envie uma imagem do objeto (ou gere uma em Criar imagem e use \"Imagem para 3D\") e inspecione o modelo aqui. Este modo não preserva shape/state.";
    case "model3d.shape":
      return "Gere o shape a partir de uma imagem. Com \"Gerar textura agora\" desligado, o mesh e o state.pt ficam salvos para texturizar depois.";
    case "model3d.texture":
      return "Escolha um shape concluído ou envie uma malha e uma referência para gerar novas texturas. Depois é possível rigar o resultado.";
    case "rig.create":
      return "Envie uma malha .glb/.gltf/.obj/.fbx — gere uma em Imagem para 3D e use \"Rigar esta malha\". O modelo rigado aparece aqui.";
    case "audio.speak":
      return "Escreva o texto, escolha a voz e clique em Gerar para ouvir aqui com a forma de onda. A fala pode virar referência musical.";
    case "audio.music":
      return "Descreva a música (e a letra, se quiser) — use uma fala ou efeito como referência musical para guiar o estilo.";
    case "audio.effect":
      return "Descreva o efeito sonoro e clique em Gerar — o resultado pode virar referência musical.";
    default:
      return "Configure a ferramenta à esquerda e clique em Gerar.";
  }
}

/** Floating action bar over the viewport: contextual chains + download + detalhes. */
function FloatingActions({
  job,
  selectedArtifact,
}: {
  job: JobSnapshot;
  selectedArtifact: Artifact | null;
}) {
  const { openLightbox } = useWorkspace();
  const artifacts = visibleArtifacts(job);
  const primary =
    selectedArtifact ||
    artifacts.find((item) => item.primary) ||
    artifacts[0] ||
    null;
  const actions = useArtifactActions(primary || null, job.tool, job);
  const [menuOpen, setMenuOpen] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const detailsRef = useRef<HTMLDivElement | null>(null);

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
            title="Mais ações"
            aria-label="Mais ações"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <IconMenu size={16} />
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
        <button type="button" className="icon-btn" title="Visualizar ampliado" onClick={() => openLightbox(primary.url, assetName(primary))}>
          <IconEye size={15} />
        </button>
      )}
      {primary && (
        <a className="icon-btn" href={`${primary.url}?download=1`} download title={`Baixar ${primary.name}`}>
          <IconDownload size={15} />
        </a>
      )}
      <div className="va-details-wrap" ref={detailsRef}>
        <button
          type="button"
          className={`icon-btn${detailsOpen ? " active" : ""}`}
          title="Detalhes do asset"
          aria-label="Detalhes do asset"
          aria-haspopup="dialog"
          aria-expanded={detailsOpen}
          onClick={() => setDetailsOpen((open) => !open)}
        >
          <IconInfo size={15} />
        </button>
        {detailsOpen && (
          <JobDetailsPopover job={job} artifact={primary} onClose={() => setDetailsOpen(false)} />
        )}
      </div>
    </div>
  );
}
