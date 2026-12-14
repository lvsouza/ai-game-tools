import { useEffect, useMemo, useRef, useState } from "react";
import { useJobDetail } from "../hooks/useJobDetail";
import { useWorkspace } from "../state/store";
import { formatDateTime } from "../api/client";
import { iconFor } from "./ToolRail";
import { ImageResultView, FallbackArtifacts } from "./ArtifactViews";
import { useArtifactActions, type ArtifactAction } from "./ArtifactViews";
import { WaveformPlayer } from "./WaveformPlayer";
import { AudioPlayer } from "./AudioPlayer";
import { CompareSlider } from "./CompareSlider";
import { ImageArtifact } from "./ImageViewer";
import { LazyModel3DViewer } from "./Model3DViewerLazy";
import { AnimationWorkspace } from "./AnimationWorkspace";
import { IconDownload, IconEye, IconFile, IconMenu, IconSparkles } from "./icons";
import { isTerminal, type Artifact, type JobSnapshot } from "../types";
import { visibleArtifacts } from "../tools/shared";

/**
 * O viewport central é a área principal de trabalho: fundo escuro full-bleed,
 * conteúdo específico por ferramenta e estados claros (vazio, processando, pronto).
 */
export function Viewport() {
  const { toolId, selectedJobId, selectedAssetKey } = useWorkspace();
  const job = useJobDetail(selectedJobId);
  const visible = job ? visibleArtifacts(job) : [];
  const selectedArtifact = job
    ? visible.find((item) => `${job.id}:${item.url}` === selectedAssetKey) ||
      visible.find((item) => item.primary) ||
      visible[0] ||
      null
    : null;
  const tool = useWorkspace().config?.tools?.[toolId || ""] || null;
  const viewedTool = useWorkspace().config?.tools?.[job?.tool || ""] || tool;

  const Icon = iconFor(toolId || "", tool?.ui?.icon);

  if (toolId === "animation.create") {
    return <AnimationWorkspace />;
  }

  return (
    <section className="viewport">
      {!job && (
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

      {job && !isTerminal(job.status) && (
        <div className="viewport-busy">
          <span className="spinner large" />
          <p style={{ fontWeight: 600 }}>
            {job.status === "queued" ? "Aguardando na fila" : "Gerando…"}
          </p>
          <p className="muted" style={{ fontSize: 12.5 }}>
            {viewedTool?.label} · job {job.id} — você pode usar outras ferramentas enquanto isso
          </p>
        </div>
      )}

      {job && isTerminal(job.status) && job.status === "error" && (
        <JobErrorView job={job} />
      )}

      {job && isTerminal(job.status) && job.status !== "error" && (
        <ToolViewport job={job} toolId={job.tool} selectedArtifact={selectedArtifact} />
      )}
    </section>
  );
}

function JobErrorView({ job }: { job: JobSnapshot }) {
  const { assetsOpen, toggleAssets, setAssetsTab } = useWorkspace();
  const logLines = job.log
    .filter((entry) => entry.stream === "stderr")
    .slice(-12)
    .map((entry) => entry.text);

  const openDetails = () => {
    setAssetsTab("details");
    if (!assetsOpen) toggleAssets();
  };

  return (
    <div className="viewport-error">
      <div className="error-details-head">
        <div>
          <span className="eyebrow">Job com erro</span>
          <h2>{job.label || job.tool}</h2>
        </div>
        <button type="button" className="btn subtle small" onClick={openDetails}>
          Abrir detalhes
        </button>
      </div>

      <div className="error-banner">
        <span>{job.error || "O processo terminou com erro."}</span>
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

interface ToolViewportProps {
  job: JobSnapshot;
  toolId: string;
  selectedArtifact: Artifact | null;
}

/** Renders the artifacts of a finished job with the viewer suited to the tool. */
function ToolViewport({ job, toolId, selectedArtifact }: ToolViewportProps) {
  const { getFile } = useWorkspace();
  const artifacts = visibleArtifacts(job);

  const images = useMemo(() => artifacts.filter((item) => item.type === "image"), [artifacts]);
  const audio = useMemo(() => artifacts.filter((item) => item.type === "audio"), [artifacts]);
  const models = useMemo(() => artifacts.filter((item) => item.type === "model"), [artifacts]);

  if (toolId === "image.create") {
    return (
      <div className="viewport-body">
        <ImageResultView
          artifacts={artifacts}
          selectedUrl={
            selectedArtifact?.type === "image" ? selectedArtifact.url : undefined
          }
        />
        <FloatingActions job={job} selectedArtifact={selectedArtifact} />
      </div>
    );
  }

  if (toolId === "image.edit") {
    const result =
      selectedArtifact?.type === "image" ? selectedArtifact : images[0];
    const original = getFile("image.edit", "ref_image")?.blobUrl;
    return (
      <div className="viewport-body">
        {result && original ? (
          <div className="viewport-stage">
            <CompareSlider beforeUrl={original} afterUrl={result.url} />
          </div>
        ) : result ? (
          <div className="viewport-stage">
            <ImageArtifact artifact={result} />
            <p className="hint" style={{ textAlign: "center" }}>
              Carregue a imagem original novamente (ou selecione outro job em Assets) para comparar antes/depois.
            </p>
          </div>
        ) : (
          <FallbackArtifacts artifacts={artifacts} />
        )}
        <FloatingActions job={job} selectedArtifact={selectedArtifact} />
      </div>
    );
  }

  if (
    toolId === "model3d.create" ||
    toolId === "model3d.shape" ||
    toolId === "model3d.texture" ||
    toolId === "animation.retarget"
  ) {
    const previews = images;
    const model =
      selectedArtifact?.type === "model" ? selectedArtifact : models[0];
    return (
      <div className="viewport-body">
        <div className="viewport-stage">
          {model ? (
            <LazyModel3DViewer url={model.url} name={model.name} />
          ) : (
            <FallbackArtifacts artifacts={artifacts} />
          )}
        </div>
        {previews.length > 0 && (
          <div className="viewport-strip">
            {previews.map((artifact) => (
              <a key={artifact.url} className="strip-thumb" href={artifact.url} target="_blank" rel="noopener">
                <img src={artifact.url} alt={artifact.name} loading="lazy" draggable={false} />
              </a>
            ))}
          </div>
        )}
        <FloatingActions job={job} selectedArtifact={selectedArtifact} />
      </div>
    );
  }

  if (toolId === "rig.create") {
    const model =
      selectedArtifact?.type === "model" ? selectedArtifact : models[0];
    return (
      <div className="viewport-body">
        <div className="viewport-stage">
          {model ? (
            <LazyModel3DViewer url={model.url} name={model.name} />
          ) : (
            <FallbackArtifacts artifacts={artifacts} />
          )}
        </div>
        <FloatingActions job={job} selectedArtifact={selectedArtifact} />
      </div>
    );
  }

  if (toolId.startsWith("audio.")) {
    const primary =
      selectedArtifact?.type === "audio" ? selectedArtifact : audio[0];
    return (
      <div className="viewport-body">
        {primary ? (
          <div className="viewport-audio">
            <WaveformPlayer artifact={primary} />
            {audio.length > 1 && (
              <div className="audio-list">
                {audio.slice(1).map((artifact, index) => (
                  <AudioPlayer key={artifact.url} artifact={artifact} index={index + 2} />
                ))}
              </div>
            )}
          </div>
        ) : (
          <FallbackArtifacts artifacts={artifacts} />
        )}
        <FloatingActions job={job} selectedArtifact={selectedArtifact} />
      </div>
    );
  }

  if (images.length > 0) {
    return (
      <div className="viewport-body">
        <ImageResultView
          artifacts={artifacts}
          selectedUrl={
            selectedArtifact?.type === "image" ? selectedArtifact.url : undefined
          }
        />
        <FloatingActions job={job} selectedArtifact={selectedArtifact} />
      </div>
    );
  }

  return (
    <div className="viewport-body">
      <FallbackArtifacts artifacts={artifacts} />
      <FloatingActions job={job} selectedArtifact={selectedArtifact} />
    </div>
  );
}

/** Floating action bar over the viewport: contextual chains + download. */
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
    artifacts[0];
  const actions = useArtifactActions(primary || null, job.tool, job);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setMenuOpen(false);
  }, [primary?.url]);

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

  if (!primary) return null;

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
      {primary.type === "image" && (
        <button type="button" className="icon-btn" title="Visualizar ampliado" onClick={() => openLightbox(primary.url, primary.name)}>
          <IconEye size={15} />
        </button>
      )}
      <a className="icon-btn" href={`${primary.url}?download=1`} download title={`Baixar ${primary.name}`}>
        <IconDownload size={15} />
      </a>
      <span className="va-name">
        <IconFile size={13} /> {primary.name}
      </span>
    </div>
  );
}
