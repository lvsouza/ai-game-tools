import { useEffect, useState } from "react";
import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";
import { BoneMappingPanel } from "../components/BoneMappingPanel";
import { AnimationModelPanel } from "../components/AnimationModelPanel";
import { AnimationCatalog } from "../components/AnimationCatalog";
import { animationEngine, type RetargetMode } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";

const TOOL_ID = "animation.create";
type SourceTab = "upload" | "catalog";

/**
 * Animação — editor client-side com duas abas de fonte: upload de um arquivo
 * animado ou catálogo de animações prontas (Mesh2Motion). O preview é ao vivo
 * no viewport; o resultado é exportado como GLB.
 */
export function AnimationTool() {
  const tool = useTool(TOOL_ID);
  const { getFile, getValue, setValue } = useWorkspace();
  const state = useAnimationState();
  const [tab, setTab] = useState<SourceTab>("upload");
  const toolId = tool?.id ?? TOOL_ID;
  const targetMeta = getFile(toolId, "target");
  const sourceMeta = getFile(toolId, "animation_source");
  const targetUrl = targetMeta?.blobUrl;
  const sourceUrl = sourceMeta?.blobUrl;

  useEffect(() => {
    if (targetUrl && targetUrl !== state.targetUrl) {
      void animationEngine.loadTarget(targetUrl, targetMeta?.name || "rig");
    }
    if (!targetMeta && state.targetUrl) animationEngine.clearTarget();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetUrl, state.targetUrl]);

  useEffect(() => {
    if (sourceUrl && sourceUrl !== state.sourceUrl) {
      void animationEngine.loadSource(sourceUrl, sourceMeta?.name || "anim", {
        kind: "upload",
      });
    }
    if (!sourceMeta && state.sourceUrl && state.sourceKind === "upload") {
      animationEngine.clearSource();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceUrl, state.sourceUrl, state.sourceKind]);

  const retargetModeValue = String(getValue(toolId, "retarget_mode") || "retarget");
  const rootMotionValue = getValue(toolId, "root_motion") !== false;

  useEffect(() => {
    const mode = (retargetModeValue as RetargetMode) || "retarget";
    if (mode !== animationEngine.getState().mode) animationEngine.setMode(mode);
    if (rootMotionValue !== animationEngine.getState().rootMotion) {
      animationEngine.setRootMotion(rootMotionValue);
    }
  }, [retargetModeValue, rootMotionValue]);

  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const selectedCount = state.clips.filter((clip) => clip.selected).length;

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.target} label="Modelo rigado" />
      <CanvasSourceButton toolId={tool.id} field={fields.target} types={["model"]} />

      <div className="anim-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "upload"}
          className={`assets-tab${tab === "upload" ? " active" : ""}`}
          onClick={() => setTab("upload")}
        >
          Upload
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "catalog"}
          className={`assets-tab${tab === "catalog" ? " active" : ""}`}
          onClick={() => setTab("catalog")}
        >
          Catálogo
        </button>
      </div>

      {tab === "upload" ? (
        <>
          <UploadArea
            toolId={tool.id}
            field={fields.animation_source}
            label="Animação (GLB/GLTF/FBX)"
          />
          <CanvasSourceButton
            toolId={tool.id}
            field={fields.animation_source}
            types={["model"]}
          />
          <p className="hint">
            Envie um arquivo com clipes (inclusive rigs/arquivos animados feitos no
            Mixamo) para aplicar ao modelo acima. A animação é usada na hora e não é
            adicionada ao catálogo.
          </p>
        </>
      ) : (
        <AnimationCatalog />
      )}

      {(state.status === "loading" || state.error) && (
        <p className={`hint${state.error ? " anim-error" : ""}`}>
          {state.error || state.message}
        </p>
      )}

      {state.catalogKey && (
        <p className="hint">
          Fonte: catálogo · {state.sourceName}
          {state.sourceRig ? ` (${state.sourceRig})` : ""}
        </p>
      )}

      {state.targetBones.length > 0 && state.sourceBones.length > 0 && (
        <p className={`hint${state.usableClips === 0 ? " anim-error" : ""}`}>
          Mapeamento: {state.mappedBones} ossos · {state.usableClips} clipe
          {state.usableClips === 1 ? "" : "s"} com tracks.
          {state.mappingSource === "position"
            ? " Auto-mapeamento por posição aplicado — revise no painel."
            : ""}
          {state.usableClips === 0
            ? " Nenhum track gerado: use Nomes/Posição ou mapeie manualmente."
            : ""}
        </p>
      )}

      {state.targetBones.length > 0 && (
        <SettingsCard title="Retarget">
          <FieldRenderer
            field={fields.retarget_mode}
            value={getValue(tool.id, "retarget_mode")}
            onChange={(value) => {
              setValue(tool.id, "retarget_mode", value);
              animationEngine.setMode((value as RetargetMode) || "retarget");
            }}
          />
          <FieldRenderer
            field={fields.root_motion}
            value={getValue(tool.id, "root_motion")}
            onChange={(value) => {
              setValue(tool.id, "root_motion", value);
              animationEngine.setRootMotion(value === true);
            }}
          />
        </SettingsCard>
      )}

      {state.clips.length > 0 && (
        <SettingsCard
          title={`Animações (${selectedCount} selecionada${selectedCount === 1 ? "" : "s"})`}
        >
          <div className="anim-clip-list">
            {state.clips.map((clip) => (
              <div
                key={clip.key}
                className={`anim-clip-row${clip.key === state.activeClip ? " active" : ""}`}
              >
                <input
                  type="checkbox"
                  checked={clip.selected}
                  onChange={() => animationEngine.toggleClip(clip.key)}
                  title="Incluir no preview e na exportação"
                />
                <button
                  type="button"
                  className="anim-clip-name"
                  onClick={() => animationEngine.setActiveClip(clip.key)}
                  title="Pré-visualizar este clipe"
                >
                  {clip.name}
                </button>
                <span className="anim-clip-origin">
                  {clip.origin === "source" ? "origem" : "rig"}
                </span>
                <span className="anim-clip-duration">{clip.duration.toFixed(2)}s</span>
              </div>
            ))}
          </div>
        </SettingsCard>
      )}

      <AnimationModelPanel />
      <BoneMappingPanel />
    </>
  );
}
