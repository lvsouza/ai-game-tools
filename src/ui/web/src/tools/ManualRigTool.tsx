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
  { id: "model", label: "Model" },
  { id: "preset", label: "Preset" },
  { id: "joints", label: "Joints" },
  { id: "weights", label: "Weights" },
  { id: "test", label: "Test" },
];

const HAND_VARIANTS: HandVariant[] = [
  "all-fingers",
  "thumb-and-index",
  "simplified-hand",
  "single-bone",
];

const EDIT_MODES = [
  { value: "drag", label: "Drag", title: "Drag on the mesh" },
  { value: "gizmo", label: "Gizmo", title: "Gizmo" },
  { value: "model", label: "Model", title: "Move model" },
] as const;

const WEIGHT_MODES: { value: WeightPaintMode; label: string }[] = [
  { value: "add", label: "Add" },
  { value: "subtract", label: "Subtract" },
  { value: "smooth", label: "Smooth" },
];

export function ManualRigTool() {
  const tool = useTool("rig.manual");
  const { getFile, toast, t } = useWorkspace();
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
    void manualRigEngine.loadModel(modelUrl, modelMeta?.name || "model.glb");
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
      if (manualRigEngine.getState().skinReady) toast(t("Weights calculated and model bound."), "ok");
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
    toast(t("Layout exported as rig-layout.json."), "ok");
  };

  const importLayout = async (file: File) => {
    try {
      const parsed = JSON.parse(await file.text()) as Record<string, unknown>;
      await manualRigEngine.importLayout(parsed);
      toast(t("Layout imported."), "ok");
    } catch (error) {
      toast(
        t("Failed to import layout: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    }
  };

  const copyCliCommand = async () => {
    const modelName = modelMeta?.name || "model.glb";
    const base = modelName.replace(/\.(glb|gltf|fbx)$/i, "");
    const preset = state.presetId || "human";
    const clips = state.selectedClipIds.length
      ? ` --clips ${state.selectedClipIds.join(",")}`
      : "";
    const command = `aigametools rig manual create ${modelName} --preset ${preset} --hand ${state.handType} --layout rig-layout.json${clips} -o ${base}-rigged.glb`;
    try {
      await navigator.clipboard.writeText(command);
      toast(t("CLI command copied."), "ok");
    } catch {
      toast(command, "info");
    }
  };

  const clearWeights = async () => {
    if (clearingWeights) return;
    setClearingWeights(true);
    try {
      await manualRigEngine.clearWeightPaint();
      toast(t("Manual painting cleared; automatic weights recalculated."), "info");
    } finally {
      setClearingWeights(false);
    }
  };

  return (
    <>
      <Tabs
        tabs={STEPS.map((step) => ({ ...step, label: t(step.label) }))}
        value={state.step}
        onChange={(step) => manualRigEngine.setStep(step)}
        ariaLabel={t("Manual rig steps")}
        className="rig-steps"
      />

      {state.error && <p className="hint anim-error">{state.error}</p>}
      {state.status === "loading" && (
        <p className="hint">
          <span className="spinner" /> {state.message || t("Loading…")}
        </p>
      )}

      {state.step === "model" && (
        <>
          <UploadArea
            toolId={tool.id}
            field={fields.model}
            label={t("Model to rig (.glb/.gltf/.fbx)")}
            preview
          />
          <CanvasSourceButton
            toolId={tool.id}
            field={fields.model}
            types={["model"]}
          />
          <p className="hint">
            {t(
              "Send a mesh without a rig. The chosen skeleton will be fitted inside it with manual positioning and weight binding."
            )}
          </p>
          {state.modelLoaded && (
            <FormSection title={t("Model loaded")}>
              <p className="hint">{state.modelName}</p>
              <FormActions>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => manualRigEngine.setEditMode("model")}
                >
                  {t("Move model in viewport")}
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
            <FormField id="rig-hand-variant" label={t("Hand variant")}>
              <select
                id="rig-hand-variant"
                value={state.handType}
                onChange={(event) =>
                  manualRigEngine.setHandType(event.target.value as HandVariant)
                }
              >
                {HAND_VARIANTS.map((variant) => (
                  <option key={variant} value={variant}>
                    {t(handVariantLabel(variant))}
                  </option>
                ))}
              </select>
            </FormField>
          )}
          {state.skeletonLoaded && (
            <FormSection title={t("Skeleton scale")}>
              <FormField
                id="rig-skeleton-scale"
                label={t("Scale")}
                hint={
                  selectedPreset
                    ? t("Preset: {preset} · tracking bone: {bone}", {
                        preset: selectedPreset.label,
                        bone: selectedPreset.position_bone,
                      })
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
                  onClick={() => manualRigEngine.alignSkeleton()}
                >
                  {t("Fit to model")}
                </button>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => manualRigEngine.resetSkeleton()}
                >
                  {t("Reset")}
                </button>
              </FormActions>
            </FormSection>
          )}
        </>
      )}

      {state.step === "joints" && (
        <>
          {!state.skeletonLoaded || !state.modelLoaded ? (
            <p className="hint">{t("Load the model and choose a preset before positioning the joints.")}</p>
          ) : (
            <>
              <FormSection title={t("Edit mode")}>
                <SegmentedControl
                  options={EDIT_MODES.map((mode) => ({
                    ...mode,
                    label: t(mode.label),
                    title: t(mode.title),
                  }))}
                  value={state.editMode}
                  onChange={(mode) => manualRigEngine.setEditMode(mode)}
                  ariaLabel={t("Joint edit mode")}
                />
                <SwitchControl
                  checked={state.mirrorMode}
                  onChange={(checked) => manualRigEngine.setMirrorMode(checked)}
                  label={t("Mirror sides")}
                  description={t("Copies movement/rotation to the opposite bone.")}
                />
                <SwitchControl
                  checked={state.independentMovement}
                  onChange={(checked) => manualRigEngine.setIndependentMovement(checked)}
                  label={t("Move child independently")}
                  description={t("Children stay still when moving the parent.")}
                />
                <FormActions>
                  <button
                    type="button"
                    className="btn subtle small"
                    disabled={state.undoCount === 0}
                    title={t("Undo (Ctrl+Z)")}
                    onClick={() => manualRigEngine.undo()}
                  >
                    Undo
                  </button>
                  <button
                    type="button"
                    className="btn subtle small"
                    disabled={state.redoCount === 0}
                    title={t("Redo (Ctrl+Shift+Z)")}
                    onClick={() => manualRigEngine.redo()}
                  >
                    Redo
                  </button>
                  <button
                    type="button"
                    className="btn subtle small"
                    onClick={() => manualRigEngine.alignSkeleton()}
                  >
                    {t("Align")}
                  </button>
                </FormActions>
              </FormSection>

              <FormSection title={t("Bones ({count})", { count: state.bones.length })}>
                <FormField id="rig-bone-filter" label={t("Filter")}>
                  <input
                    id="rig-bone-filter"
                    type="text"
                    placeholder={t("Bone name…")}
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
                    ? t("Calculating… {percent}%", {
                        percent: Math.round(state.skinProgress * 100),
                      })
                    : t("Calculate weights and bind")}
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
                {t(
                  "Generate the automatic weights before painting manually. You can enable head correction for characters with a large head."
                )}
              </p>
              <SwitchControl
                checked={state.headCorrection}
                disabled={state.presetId !== "human"}
                onChange={(checked) => manualRigEngine.setHeadCorrection(checked)}
                label={t("Head weight correction")}
                description={t("Available for the Human preset.")}
              />
              <FormField id="rig-head-plane" label={t("Head cut plane height")}>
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
                    ? t("Calculating… {percent}%", {
                        percent: Math.round(state.skinProgress * 100),
                      })
                    : t("Calculate weights (Bind)")}
                </button>
              </FormActions>
            </>
          ) : (
            <>
              {state.skinDirty && (
                <p className="hint anim-error">
                  {t("The skeleton changed after binding. Recalculate the weights to update.")}
                </p>
              )}
              <FormActions>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => void bind()}
                  disabled={binding || state.skinning}
                >
                  {t("Recalculate weights")}
                </button>
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() => manualRigEngine.setWeightPreview(!state.weightPreview)}
                >
                  {t("Weight colors: {value}", {
                    value: state.weightPreview ? "on" : "off",
                  })}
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
                    {state.weightPaintEnabled ? t("Stop painting") : t("Start painting")}
                  </button>
                </FormActions>
                <FormField id="rig-weight-bone" label={t("Bone")}>
                  <select
                    id="rig-weight-bone"
                    value={state.weightPaintBone || ""}
                    onChange={(event) =>
                      manualRigEngine.setWeightPaintBone(event.target.value || null)
                    }
                  >
                    <option value="">{t("select…")}</option>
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
                  options={WEIGHT_MODES.map((mode) => ({ ...mode, label: t(mode.label) }))}
                  value={state.weightPaintMode}
                  onChange={(mode) => manualRigEngine.setWeightPaintMode(mode)}
                  ariaLabel={t("Paint mode")}
                />
                <FormField id="rig-brush-radius" label={t("Brush radius")}>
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
                <FormField id="rig-brush-strength" label={t("Strength")}>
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
                  label={t("Mirror painting")}
                  description={t("Paints the opposite side with the mirrored bone.")}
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
                    {t("Clear painting")}
                  </button>
                </FormActions>
                <p className="hint">
                  {t(
                    "{count} vertex(es) with manual painting. Smooth mode does not depend on the selected bone.",
                    { count: state.weightPaintedCount }
                  )}
                </p>
              </FormSection>
            </>
          )}
        </>
      )}

      {state.step === "test" && (
        <>
          {!state.skinReady ? (
            <p className="hint">{t("Bind/skin before testing animations.")}</p>
          ) : (
            <>
              <FormSection title={t("Preset clips ({count})", { count: state.clips.length })}>
                <div className="rig-clip-list">
                  {state.clips.map((clip) => (
                    <div key={clip.id} className="rig-clip-row">
                      <input
                        type="checkbox"
                        checked={state.selectedClipIds.includes(clip.id)}
                        onChange={() => manualRigEngine.toggleClipSelection(clip.id)}
                        title={t("Include in exported GLB")}
                      />
                      <button
                        type="button"
                        className={`anim-clip-name${state.previewClipId === clip.id ? " active" : ""}`}
                        onClick={() => void manualRigEngine.previewClip(clip.id)}
                        title={t("Preview clip")}
                      >
                        {clip.name}
                      </button>
                      <span className="anim-clip-duration">{clip.duration.toFixed(2)}s</span>
                    </div>
                  ))}
                  {state.clips.length === 0 && (
                    <p className="hint">{t("No clip found for this preset.")}</p>
                  )}
                </div>
                {state.previewClipId && (
                  <FormActions>
                    <button
                      type="button"
                      className="btn subtle small"
                      onClick={() => manualRigEngine.stopPreview()}
                    >
                      {t("Stop preview")}
                    </button>
                  </FormActions>
                )}
              </FormSection>
              <p className="hint">
                {t(
                  "Select the clips that should go into the exported GLB and use the action button at the bottom to export."
                )}
              </p>
            </>
          )}
        </>
      )}

      {state.skeletonLoaded && (
        <DisclosureSection title="Layout / CLI">
          <FormActions>
            <button type="button" className="btn subtle small" onClick={exportLayout}>
              {t("Export layout JSON")}
            </button>
            <button
              type="button"
              className="btn subtle small"
              onClick={() => layoutInputRef.current?.click()}
            >
              {t("Import layout JSON")}
            </button>
            <button type="button" className="btn subtle small" onClick={() => void copyCliCommand()}>
              {t("Copy CLI command")}
            </button>
          </FormActions>
          <p className="hint">
            {t(
              "The layout stores preset, joints, skin options, painted weights and clips to reproduce the result via"
            )}{" "}
            <code>aigametools rig manual</code>.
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
