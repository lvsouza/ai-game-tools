import { useEffect, useMemo, useRef, useState } from "react";
import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";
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
      <div className="anim-tabs rig-steps" role="tablist" aria-label="Etapas do rig manual">
        {STEPS.map((step) => (
          <button
            key={step.id}
            type="button"
            role="tab"
            aria-selected={state.step === step.id}
            className={`assets-tab${state.step === step.id ? " active" : ""}`}
            onClick={() => manualRigEngine.setStep(step.id)}
          >
            {step.label}
          </button>
        ))}
      </div>

      {state.skeletonLoaded && (
        <SettingsCard title="Layout / CLI">
          <div className="anim-align-actions">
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
          </div>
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
        </SettingsCard>
      )}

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
            <SettingsCard title="Modelo carregado">
              <p className="hint">{state.modelName}</p>
              <button
                type="button"
                className="btn subtle small"
                onClick={() => manualRigEngine.setEditMode("model")}
              >
                Mover modelo no viewport
              </button>
            </SettingsCard>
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
            <div className="field">
              <label>Variante de mão</label>
              <select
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
            </div>
          )}
          {state.skeletonLoaded && (
            <SettingsCard title="Escala do esqueleto">
              <div className="slider-field">
                <div className="range-wrap">
                  <input
                    type="range"
                    min={0.05}
                    max={5}
                    step={0.01}
                    value={state.skeletonScale}
                    onChange={(event) =>
                      manualRigEngine.setSkeletonScale(Number(event.target.value))
                    }
                  />
                  <span className="slider-value">
                    {Math.round(state.skeletonScale * 100)}%
                  </span>
                </div>
              </div>
              <div className="anim-align-actions">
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
              </div>
              {selectedPreset && (
                <p className="hint">
                  Preset: {selectedPreset.label} · osso de rastreamento:{" "}
                  {selectedPreset.position_bone}
                </p>
              )}
            </SettingsCard>
          )}
        </>
      )}

      {state.step === "joints" && (
        <>
          {!state.skeletonLoaded || !state.modelLoaded ? (
            <p className="hint">Carregue o modelo e escolha um preset antes de posicionar as juntas.</p>
          ) : (
            <>
              <SettingsCard title="Modo de edição">
                <div className="segmented">
                  {(
                    [
                      ["drag", "Arrastar na malha"],
                      ["gizmo", "Gizmo"],
                      ["model", "Mover modelo"],
                    ] as const
                  ).map(([mode, label]) => (
                    <button
                      key={mode}
                      type="button"
                      className={state.editMode === mode ? "active" : ""}
                      onClick={() => manualRigEngine.setEditMode(mode)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <label className="switch anim-ghost-toggle">
                  <input
                    type="checkbox"
                    checked={state.mirrorMode}
                    onChange={(event) => manualRigEngine.setMirrorMode(event.target.checked)}
                  />
                  <span className="track" />
                  <span className="switch-text">
                    <span className="switch-title">Espelhar lados</span>
                    <span className="switch-help">Copia movimento/rotação para o osso oposto.</span>
                  </span>
                </label>
                <label className="switch anim-ghost-toggle">
                  <input
                    type="checkbox"
                    checked={state.independentMovement}
                    onChange={(event) =>
                      manualRigEngine.setIndependentMovement(event.target.checked)
                    }
                  />
                  <span className="track" />
                  <span className="switch-text">
                    <span className="switch-title">Mover filho independente</span>
                    <span className="switch-help">Filhos ficam parados ao mover o pai.</span>
                  </span>
                </label>
                <div className="anim-align-actions">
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
                </div>
              </SettingsCard>

              <SettingsCard title={`Ossos (${state.bones.length})`}>
                <input
                  type="text"
                  placeholder="Filtrar ossos…"
                  value={boneFilter}
                  onChange={(event) => setBoneFilter(event.target.value)}
                />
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
              </SettingsCard>
              <button type="button" className="btn primary small" onClick={() => void bind()} disabled={binding || state.skinning}>
                {state.skinning
                  ? `Calculando… ${Math.round(state.skinProgress * 100)}%`
                  : "Calcular pesos e vincular"}
              </button>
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
              <label className="switch anim-ghost-toggle">
                <input
                  type="checkbox"
                  checked={state.headCorrection}
                  disabled={state.presetId !== "human"}
                  onChange={(event) =>
                    manualRigEngine.setHeadCorrection(event.target.checked)
                  }
                />
                <span className="track" />
                <span className="switch-text">
                  <span className="switch-title">Correção de peso da cabeça</span>
                  <span className="switch-help">Disponível para preset Humano.</span>
                </span>
              </label>
              <div className="field">
                <label>Altura do plano de corte da cabeça</label>
                <input
                  type="number"
                  step={0.05}
                  value={state.headPlaneHeight}
                  onChange={(event) =>
                    manualRigEngine.setHeadPlaneHeight(Number(event.target.value) || 0)
                  }
                />
              </div>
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
            </>
          ) : (
            <>
              {state.skinDirty && (
                <p className="hint anim-error">
                  O esqueleto foi alterado depois do bind. Recalcule os pesos para atualizar.
                </p>
              )}
              <div className="anim-align-actions">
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
              </div>
              <SettingsCard title="Weight painting">
                <button
                  type="button"
                  className={`btn ${state.weightPaintEnabled ? "primary" : "subtle"} small`}
                  onClick={() =>
                    manualRigEngine.setWeightPaintEnabled(!state.weightPaintEnabled)
                  }
                >
                  {state.weightPaintEnabled ? "Parar de pintar" : "Iniciar pintura"}
                </button>
                <div className="field">
                  <label>Osso</label>
                  <select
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
                </div>
                <div className="segmented">
                  {(["add", "subtract", "smooth"] as WeightPaintMode[]).map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      className={state.weightPaintMode === mode ? "active" : ""}
                      onClick={() => manualRigEngine.setWeightPaintMode(mode)}
                    >
                      {mode === "add" ? "Adicionar" : mode === "subtract" ? "Subtrair" : "Suavizar"}
                    </button>
                  ))}
                </div>
                <div className="field">
                  <label>Raio do brush ({state.weightBrushRadius}px)</label>
                  <input
                    type="range"
                    min={6}
                    max={120}
                    step={1}
                    value={state.weightBrushRadius}
                    onChange={(event) =>
                      manualRigEngine.setWeightBrushRadius(Number(event.target.value))
                    }
                  />
                </div>
                <div className="field">
                  <label>Força ({state.weightBrushStrength.toFixed(2)})</label>
                  <input
                    type="range"
                    min={0.05}
                    max={1}
                    step={0.05}
                    value={state.weightBrushStrength}
                    onChange={(event) =>
                      manualRigEngine.setWeightBrushStrength(Number(event.target.value))
                    }
                  />
                </div>
                <label className="switch anim-ghost-toggle">
                  <input
                    type="checkbox"
                    checked={state.weightMirror}
                    onChange={(event) =>
                      manualRigEngine.setWeightMirror(event.target.checked)
                    }
                  />
                  <span className="track" />
                  <span className="switch-text">
                    <span className="switch-title">Espelhar pintura</span>
                    <span className="switch-help">Pinta o lado oposto com o osso espelhado.</span>
                  </span>
                </label>
                <div className="anim-align-actions">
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
                </div>
                <p className="hint">
                  {state.weightPaintedCount} vértice(s) com pintura manual. Modo suavizar não
                  depende do osso selecionado.
                </p>
              </SettingsCard>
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
              <SettingsCard title={`Clipes do preset (${state.clips.length})`}>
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
                  <button
                    type="button"
                    className="btn subtle small"
                    onClick={() => manualRigEngine.stopPreview()}
                  >
                    Parar preview
                  </button>
                )}
              </SettingsCard>
              <p className="hint">
                Selecione os clipes que devem entrar no GLB exportado e use o botão de ação
                no rodapé para exportar.
              </p>
            </>
          )}
        </>
      )}
    </>
  );
}
