import { animationEngine, type ModelAdjust } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { useWorkspace } from "../state/store";
import { Collapsible } from "./AdvancedSettings";
import { SwitchControl } from "./FormControls";

type AdjustTarget = "target" | "source";

function NumberField({
  label,
  value,
  step = 0.1,
  onChange,
}: {
  label: string;
  value: number;
  step?: number;
  onChange: (value: number) => void;
}) {
  return (
    <label className="anim-adjust-field">
      <span>{label}</span>
      <input
        type="number"
        step={step}
        value={Number.isFinite(value) ? value : 0}
        onChange={(event) => {
          const next = Number(event.target.value);
          onChange(Number.isFinite(next) ? next : 0);
        }}
      />
    </label>
  );
}

function AxisFields({
  prefix,
  values,
  step = 1,
  onChange,
}: {
  prefix: string;
  values: [number, number, number];
  step?: number;
  onChange: (values: [number, number, number]) => void;
}) {
  return (
    <div className="anim-adjust-row">
      {(["X", "Y", "Z"] as const).map((axis, index) => (
        <NumberField
          key={axis}
          label={`${prefix} ${axis}`}
          value={values[index]}
          step={step}
          onChange={(value) => {
            const next: [number, number, number] = [...values];
            next[index] = value;
            onChange(next);
          }}
        />
      ))}
    </div>
  );
}

function AdjustControls({
  kind,
  adjust,
}: {
  kind: AdjustTarget;
  adjust: ModelAdjust;
}) {
  const { t } = useWorkspace();
  const apply = (patch: Partial<ModelAdjust>) => {
    if (kind === "target") animationEngine.setTargetAdjust(patch);
    else animationEngine.setSourceAdjust(patch);
  };
  return (
    <div className="anim-adjust">
      <div className="anim-adjust-head">
        <strong>{kind === "target" ? t("Target model") : t("Source (ghost)")}</strong>
        <button
          type="button"
          className="btn subtle small"
          onClick={() => animationEngine.resetModelAdjust(kind)}
        >
          {t("Reset")}
        </button>
      </div>
      <div className="anim-adjust-row">
        <NumberField
          label={t("Scale")}
          value={adjust.scale}
          step={0.05}
          onChange={(scale) => apply({ scale: scale > 0 ? scale : 1 })}
        />
        <div className="anim-adjust-spacer" />
      </div>
      <AxisFields
        prefix="Rot"
        values={adjust.rotation}
        step={5}
        onChange={(rotation) => apply({ rotation })}
      />
      <AxisFields
        prefix="Pos"
        values={adjust.position}
        step={0.1}
        onChange={(position) => apply({ position })}
      />
    </div>
  );
}

/** Visual/structural adjustments for the target and the source skeleton. */
export function AnimationModelPanel() {
  const state = useAnimationState();
  const { t } = useWorkspace();
  if (state.targetBones.length === 0 && state.sourceBones.length === 0) return null;
  return (
    <Collapsible title={t("Model alignment and adjustments")} defaultOpen>
      <div className="anim-model-panel">
        <div className="anim-align-actions">
          <button
            type="button"
            className="btn primary small"
            disabled={state.targetBones.length === 0 || state.sourceBones.length === 0}
            onClick={() => animationEngine.autoAlignSource()}
            title={t("Positions, scales and rotates the source skeleton onto the target model")}
          >
            {t("Align automatically")}
          </button>
          <button
            type="button"
            className="btn subtle small"
            disabled={!state.selectedSourceBone || !state.selectedTargetBone}
            onClick={() => animationEngine.snapSelectedSourceToTarget()}
            title={t("Moves the source skeleton so the selected source bone matches the target")}
          >
            {t("Snap selected")}
          </button>
        </div>
        <p className="hint">
          {t(
            "Alignment is non-destructive: it is meant for visualizing and mapping bones; the exported GLB keeps the original target model."
          )}
        </p>
        {state.targetBones.length > 0 && (
          <>
            <SwitchControl
              checked={state.showTargetSkeleton}
              onChange={(checked) => animationEngine.setShowTargetSkeleton(checked)}
              label={t("Show target skeleton")}
              description={t("Displays the model bones so you can click and map them.")}
            />
            <AdjustControls kind="target" adjust={state.targetAdjust} />
          </>
        )}
        {state.sourceBones.length > 0 && (
          <>
            <SwitchControl
              checked={state.showSourceGhost}
              onChange={(checked) => animationEngine.setShowSourceGhost(checked)}
              label={t("Show source skeleton")}
              description={t("Cyan rest-pose skeleton to visually align the bones.")}
            />
            <SwitchControl
              checked={state.showMappingLines}
              onChange={(checked) => animationEngine.setShowMappingLines(checked)}
              label={t("Mapping lines")}
              description={t("Connects each source bone to its mapped target in the viewport.")}
            />
            <AdjustControls kind="source" adjust={state.sourceAdjust} />
          </>
        )}
      </div>
    </Collapsible>
  );
}
