import { useEffect, useMemo, useRef, useState } from "react";
import { useWorkspace, useTool } from "../state/store";
import { FormActions, FormSection } from "../components/ToolShell";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";
import {
  DisclosureSection,
  FormField,
  SegmentedControl,
  SliderControl,
  SwitchControl,
  Tabs,
} from "../components/FormControls";
import { manualRigEngine, type RigStep } from "../rig/rigEngine";
import { useManualRigState } from "../rig/useManualRig";
import { handVariantLabel, type HandVariant } from "../rig/presets";
import type { WeightPaintMode } from "../rig/weight-painting/interfaces/WeightPaintMode";

const STEPS: { id: RigStep; label: string }[] = [
  { id: "model", label: "Modelo" },
  { id: "preset", label: "Preset" },
  { id: "joints", label: "Juntas" },
  { id: "weights", label: "Pesos" },
  { id: "test", label: "Testar" },
];

const HAND_VARIANTS: HandVariant[] = [
  "all-fingers",
  "thumb-and-index",
  "simplified-hand",
  "single-bone",
];

const EDIT_MODES = [
  { value: "drag", label: "Arrastar", title: "Arrastar na malha" },
  { value: "gizmo", label: "Gizmo", title: "Gizmo" },
  { value: "model", label: "Modelo", title: "Mover modelo" },
] as const;

const WEIGHT_MODES: { value: WeightPaintMode; label: string }[] = [
  { value: "add", label: "Adicionar" },
  { value: "subtract", label: "Subtrair" },
  { value: "smooth", label: "Suavizar" },
];

export function ManualRigTool() {
  const tool = useTool("rig.manual");
  const { getFile, toast } = useWorkspace();
  const state = useManualRigState();
  const [boneFilter, setBoneFilter] = useState("");
  const loadedUrlRef = useRef<string | null>(null);
  const [binding, setBinding] = useState(false);
  const [clearingWeights, setClearingWeights] = useState(false);
  const layoutInputRef = useRef<HTMLInputElement | null>(null);
  if (!tool) return null;
  const modelMeta = getFile(tool.id, "model");
  const modelUrl = modelMeta?.blobUrl;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  useEffect(() => {
    void manualRigEngine.init();
  }, []);

  useEffect(() => {
    if (!modelUrl || loadedUrlRef.current === modelUrl) return;
    loadedUrlRef.current = modelUrl;
    void manualRigEngine.loadModel(modelUrl, modelMeta?.name || "modelo.glb");
  }, [modelUrl, modelMeta?.name]);

  const filteredBones = useMemo(() => {
    const query = boneFilter.trim().toLowerCase();
    if (!query) return state.bones;
    return state.bones.filter((bone) => bone.name.toLowerCase().includes(query));
  }, [state.bones, boneFilter]);

  const selectedPreset = state.presets.find((preset) => preset.id === state.presetId);

  const bind = async () => {
    if (binding) return;
    setBinding(true);
    try {
      await manualRigEngine.bindSkin();
      if (manualRigEngine.getState().skinReady) toast("Pesos calculados e modelo vinculado.", "ok");
    } finally {
      setBinding(false);
    }
  };

  const exportLayout = () => {
    const layout = manualRigEngine.exportLayout();
    const blob = new Blob([JSON.stringify(layout, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "rig-layout.json";
    link.click();
    URL.revokeObjectURL(url);
    toast("Layout exportado como rig-layout.json.", "ok");
  };

  const importLayout = async (file: File) => {
    try {
      const parsed = JSON.parse(await file.text()) as Record<string, unknown>;
      await manualRigEngine.importLayout(parsed);
      toast("Layout importado.", "ok");
    } catch (error) {
      toast(
        `Falha ao importar layout: ${error instanceof Error ? error.message : error}`,
        "error"
      );
    }
  };

  const copyCliCommand = async () => {
    const modelName = modelMeta?.name || "modelo.glb";
    const base = modelName.replace(/\.(glb|gltf|fbx)$/i, "");
    const preset = state.presetId || "human";
    const clips = state.selectedClipIds.length
      ? ` --clips ${state.selectedClipIds.join(",")}`
      : "";
    const command = `aigametools rig manual create ${modelName} --preset ${preset} --hand ${state.handType} --layout rig-layout.json${clips} -o ${base}-rigged.glb`;
    try {
      await navigator.clipboard.writeText(command);
      toast("Comando CLI copiado.", "ok");
    } catch {
      toast(command, "info");
    }
  };

  const clearWeights = async () => {
    if (clearingWeights) return;
    setClearingWeights(true);
    try {
      await manualRigEngine.clearWeightPaint();
      toast("Pintura manual limpa; pesos automáticos recalculados.", "info");
    } finally {
      setClearingWeights(false);
    }
  };

  return (
    <>
      <Tabs
        tabs={STEPS}
        value={state.step}
        onChange={(step) => manualRigEngine.setStep(step)}
        ariaLabel="Etapas do rig manual"
        className="rig-steps"
      />

      {state.error && <p className="hint anim-error">{state.error}</p>}
      {state.status === "loading" && (
        <p className="hint">
          <span className="spinner" /> {state.message || "Carregando…"}
        </p>
      )}

      {state.step === "model" && (
        <>
          <UploadArea
            toolId={tool.id}
            field={fields.model}
            label="Modelo para rigar (.glb/.gltf/.fbx)"
            preview
          />
          <CanvasSourceButton
            toolId={tool.id}
            field={fields.model}
            types={["model"]}
          />
          <p className="hint">
            Envie uma malha sem rig. O esqueleto escolhido será ajustado dentro dela com
            posicionamento manual e binding de pesos.
          </p>
          {state.modelLoaded && (
            <FormSection title="Modelo carregado">
              <p className="hint">{state.modelName}</p>
              <FormActions>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => manualRigEngine.setEditMode("model")}
                >
                  Mover modelo no viewport
                </button>
              </FormActions>
            </FormSection>
          )}
        </>
      )}

      {state.step === "preset" && (
        <>
          <div className="rig-preset-grid">
            {state.presets.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className={`rig-preset-card${state.presetId === preset.id ? " active" : ""}`}
                onClick={() => {
                  void manualRigEngine.selectPreset(preset.id, state.handType);
                  if (state.modelLoaded) manualRigEngine.setStep("joints");
                }}
                title={preset.label}
              >
                <img src={preset.reference} alt={preset.label} draggable={false} />
                <span>{preset.label}</span>
              </button>
            ))}
          </div>
          {state.presetId === "human" && (
            <FormField id="rig-hand-variant" label="Variante de mão">
              <select
                id="rig-hand-variant"
                value={state.handType}
                onChange={(event) =>
                  manualRigEngine.setHandType(event.target.value as HandVariant)
                }
              >
                {HAND_VARIANTS.map((variant) => (
                  <option key={variant} value={variant}>
                    {handVariantLabel(variant)}
                  </option>
                ))}
              </select>
            </FormField>
          )}
          {state.skeletonLoaded && (
            <FormSection title="Escala do esqueleto">
              <FormField
                id="rig-skeleton-scale"
                label="Escala"
                hint={
                  selectedPreset
                    ? `Preset: ${selectedPreset.label} · osso de rastreamento: ${selectedPreset.position_bone}`
                    : undefined
                }
              >
                <SliderControl
                  id="rig-skeleton-scale"
                  min={0.05}
                  max={5}
                  step={0.01}
                  value={state.skeletonScale}
                  onChange={(value) =>
                    manualRigEngine.setSkeletonScale(Number(value) || 0.05)
                  }
                />
              </FormField>
              <FormActions>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => manualRigEngine.autoFitSkeleton()}
                >
                  Ajustar ao modelo
                </button>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => manualRigEngine.resetSkeleton()}
                >
                  Resetar
                </button>
              </FormActions>
            </FormSection>
          )}
        </>
      )}

      {state.step === "joints" && (
        <>
          {!state.skeletonLoaded || !state.modelLoaded ? (
            <p className="hint">Carregue o modelo e escolha um preset antes de posicionar as juntas.</p>
          ) : (
            <>
              <FormSection title="Modo de edição">
                <SegmentedControl
                  options={EDIT_MODES}
                  value={state.editMode}
                  onChange={(mode) => manualRigEngine.setEditMode(mode)}
                  ariaLabel="Modo de edição das juntas"
                />
                <SwitchControl
                  checked={state.mirrorMode}
                  onChange={(checked) => manualRigEngine.setMirrorMode(checked)}
                  label="Espelhar lados"
                  description="Copia movimento/rotação para o osso oposto."
                />
                <SwitchControl
                  checked={state.independentMovement}
                  onChange={(checked) => manualRigEngine.setIndependentMovement(checked)}
                  label="Mover filho independente"
                  description="Filhos ficam parados ao mover o pai."
                />
                <FormActions>
                  <button
                    type="button"
                    className="btn subtle small"
                    disabled={state.undoCount === 0}
                    onClick={() => manualRigEngine.undo()}
                  >
                    Undo
                  </button>
                  <button
                    type="button"
                    className="btn subtle small"
                    disabled={state.redoCount === 0}
                    onClick={() => manualRigEngine.redo()}
                  >
                    Redo
                  </button>
                  <button
                    type="button"
                    className="btn subtle small"
                    onClick={() => manualRigEngine.autoFitSkeleton()}
                  >
                    Alinhar
                  </button>
                </FormActions>
              </FormSection>

              <FormSection title={`Ossos (${state.bones.length})`}>
                <FormField id="rig-bone-filter" label="Filtrar">
                  <input
                    id="rig-bone-filter"
                    type="text"
                    placeholder="Nome do osso…"
                    value={boneFilter}
                    onChange={(event) => setBoneFilter(event.target.value)}
                  />
                </FormField>
                <div className="rig-bone-list">
                  {filteredBones.map((bone) => (
                    <button
                      key={bone.name}
                      type="button"
                      className={`rig-bone-row${state.selectedBone === bone.name ? " active" : ""}${bone.leaf ? " leaf" : ""}`}
                      style={{ paddingLeft: `${6 + Math.min(bone.depth, 10) * 10}px` }}
                      onClick={() => manualRigEngine.selectBone(bone.name)}
                      title={bone.name}
                    >
                      <span>{bone.name}</span>
                      {bone.leaf && <em>tip</em>}
                    </button>
                  ))}
                </div>
              </FormSection>
              <FormActions>
                <button
                  type="button"
                  className="btn primary small"
                  onClick={() => void bind()}
                  disabled={binding || state.skinning}
                >
                  {state.skinning
                    ? `Calculando… ${Math.round(state.skinProgress * 100)}%`
                    : "Calcular pesos e vincular"}
                </button>
              </FormActions>
            </>
          )}
        </>
      )}

      {state.step === "weights" && (
        <>
          {!state.skinReady ? (
            <>
              <p className="hint">
                Gere os pesos automáticos antes de pintar manualmente. Você pode ativar a
                correção de cabeça para personagens com cabeça grande.
              </p>
              <SwitchControl
                checked={state.headCorrection}
                disabled={state.presetId !== "human"}
                onChange={(checked) => manualRigEngine.setHeadCorrection(checked)}
                label="Correção de peso da cabeça"
                description="Disponível para preset Humano."
              />
              <FormField id="rig-head-plane" label="Altura do plano de corte da cabeça">
                <input
                  id="rig-head-plane"
                  type="number"
                  step={0.05}
                  value={state.headPlaneHeight}
                  onChange={(event) =>
                    manualRigEngine.setHeadPlaneHeight(Number(event.target.value) || 0)
                  }
                />
              </FormField>
              <FormActions>
                <button
                  type="button"
                  className="btn primary small"
                  onClick={() => void bind()}
                  disabled={binding || state.skinning}
                >
                  {state.skinning
                    ? `Calculando… ${Math.round(state.skinProgress * 100)}%`
                    : "Calcular pesos (Bind)"}
                </button>
              </FormActions>
            </>
          ) : (
            <>
              {state.skinDirty && (
                <p className="hint anim-error">
                  O esqueleto foi alterado depois do bind. Recalcule os pesos para atualizar.
                </p>
              )}
              <FormActions>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => void bind()}
                  disabled={binding || state.skinning}
                >
                  Recalcular pesos
                </button>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => manualRigEngine.setWeightPreview(!state.weightPreview)}
                >
                  Cores de peso: {state.weightPreview ? "on" : "off"}
                </button>
              </FormActions>
              <FormSection title="Weight painting">
                <FormActions>
                  <button
                    type="button"
                    className={`btn ${state.weightPaintEnabled ? "primary" : "subtle"} small`}
                    onClick={() =>
                      manualRigEngine.setWeightPaintEnabled(!state.weightPaintEnabled)
                    }
                  >
                    {state.weightPaintEnabled ? "Parar de pintar" : "Iniciar pintura"}
                  </button>
                </FormActions>
                <FormField id="rig-weight-bone" label="Osso">
                  <select
                    id="rig-weight-bone"
                    value={state.weightPaintBone || ""}
                    onChange={(event) =>
                      manualRigEngine.setWeightPaintBone(event.target.value || null)
                    }
                  >
                    <option value="">selecione…</option>
                    {state.bones
                      .filter((bone) => !bone.leaf && bone.name !== "root")
                      .map((bone) => (
                        <option key={bone.name} value={bone.name}>
                          {bone.name}
                        </option>
                      ))}
                  </select>
                </FormField>
                <SegmentedControl
                  options={WEIGHT_MODES}
                  value={state.weightPaintMode}
                  onChange={(mode) => manualRigEngine.setWeightPaintMode(mode)}
                  ariaLabel="Modo de pintura"
                />
                <FormField id="rig-brush-radius" label="Raio do brush">
                  <SliderControl
                    id="rig-brush-radius"
                    min={6}
                    max={120}
                    step={1}
                    value={state.weightBrushRadius}
                    onChange={(value) =>
                      manualRigEngine.setWeightBrushRadius(Number(value) || 6)
                    }
                  />
                </FormField>
                <FormField id="rig-brush-strength" label="Força">
                  <SliderControl
                    id="rig-brush-strength"
                    min={0.05}
                    max={1}
                    step={0.05}
                    value={state.weightBrushStrength}
                    onChange={(value) =>
                      manualRigEngine.setWeightBrushStrength(Number(value) || 0.05)
                    }
                  />
                </FormField>
                <SwitchControl
                  checked={state.weightMirror}
                  onChange={(checked) => manualRigEngine.setWeightMirror(checked)}
                  label="Espelhar pintura"
                  description="Pinta o lado oposto com o osso espelhado."
                />
                <FormActions>
                  <button
                    type="button"
                    className="btn subtle small"
                    disabled={!state.weightUndoCount}
                    onClick={() => manualRigEngine.undoWeightStroke()}
                  >
                    Undo stroke
                  </button>
                  <button
                    type="button"
                    className="btn subtle small"
                    disabled={!state.weightRedoCount}
                    onClick={() => manualRigEngine.redoWeightStroke()}
                  >
                    Redo stroke
                  </button>
                  <button
                    type="button"
                    className="btn subtle small"
                    disabled={clearingWeights}
                    onClick={() => void clearWeights()}
                  >
                    Limpar pintura
                  </button>
                </FormActions>
                <p className="hint">
                  {state.weightPaintedCount} vértice(s) com pintura manual. Modo suavizar não
                  depende do osso selecionado.
                </p>
              </FormSection>
            </>
          )}
        </>
      )}

      {state.step === "test" && (
        <>
          {!state.skinReady ? (
            <p className="hint">Faça o bind/skinning antes de testar animações.</p>
          ) : (
            <>
              <FormSection title={`Clipes do preset (${state.clips.length})`}>
                <div className="rig-clip-list">
                  {state.clips.map((clip) => (
                    <div key={clip.id} className="rig-clip-row">
                      <input
                        type="checkbox"
                        checked={state.selectedClipIds.includes(clip.id)}
                        onChange={() => manualRigEngine.toggleClipSelection(clip.id)}
                        title="Incluir no GLB exportado"
                      />
                      <button
                        type="button"
                        className={`anim-clip-name${state.previewClipId === clip.id ? " active" : ""}`}
                        onClick={() => void manualRigEngine.previewClip(clip.id)}
                        title="Pré-visualizar clipe"
                      >
                        {clip.name}
                      </button>
                      <span className="anim-clip-duration">{clip.duration.toFixed(2)}s</span>
                    </div>
                  ))}
                  {state.clips.length === 0 && (
                    <p className="hint">Nenhum clipe encontrado para este preset.</p>
                  )}
                </div>
                {state.previewClipId && (
                  <FormActions>
                    <button
                      type="button"
                      className="btn subtle small"
                      onClick={() => manualRigEngine.stopPreview()}
                    >
                      Parar preview
                    </button>
                  </FormActions>
                )}
              </FormSection>
              <p className="hint">
                Selecione os clipes que devem entrar no GLB exportado e use o botão de ação
                no rodapé para exportar.
              </p>
            </>
          )}
        </>
      )}

      {state.skeletonLoaded && (
        <DisclosureSection title="Layout / CLI">
          <FormActions>
            <button type="button" className="btn subtle small" onClick={exportLayout}>
              Exportar layout JSON
            </button>
            <button
              type="button"
              className="btn subtle small"
              onClick={() => layoutInputRef.current?.click()}
            >
              Importar layout JSON
            </button>
            <button type="button" className="btn subtle small" onClick={() => void copyCliCommand()}>
              Copiar comando CLI
            </button>
          </FormActions>
          <p className="hint">
            O layout guarda preset, juntas, opções de skin, pesos pintados e clipes para
            reproduzir o resultado via <code>aigametools rig manual</code>.
          </p>
          <input
            ref={layoutInputRef}
            type="file"
            accept=".json,application/json"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void importLayout(file);
              event.target.value = "";
            }}
          />
        </DisclosureSection>
      )}
    </>
  );
}
