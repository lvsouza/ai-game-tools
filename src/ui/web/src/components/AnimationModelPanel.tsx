import { animationEngine, type ModelAdjust } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { Collapsible } from "./AdvancedSettings";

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
  const apply = (patch: Partial<ModelAdjust>) => {
    if (kind === "target") animationEngine.setTargetAdjust(patch);
    else animationEngine.setSourceAdjust(patch);
  };
  return (
    <div className="anim-adjust">
      <div className="anim-adjust-head">
        <strong>{kind === "target" ? "Modelo alvo" : "Origem (fantasma)"}</strong>
        <button
          type="button"
          className="btn subtle small"
          onClick={() => animationEngine.resetModelAdjust(kind)}
        >
          Resetar
        </button>
      </div>
      <div className="anim-adjust-row">
        <NumberField
          label="Escala"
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

/** Ajustes visuais/estruturais do alvo e do esqueleto de origem. */
export function AnimationModelPanel() {
  const state = useAnimationState();
  if (state.targetBones.length === 0 && state.sourceBones.length === 0) return null;
  return (
    <Collapsible title="Alinhamento e ajustes do modelo" defaultOpen>
      <div className="anim-model-panel">
        <div className="anim-align-actions">
          <button
            type="button"
            className="btn primary small"
            disabled={state.targetBones.length === 0 || state.sourceBones.length === 0}
            onClick={() => animationEngine.autoAlignSource()}
            title="Posiciona, escala e rotaciona o esqueleto da origem sobre o modelo alvo"
          >
            Alinhar automaticamente
          </button>
          <button
            type="button"
            className="btn subtle small"
            disabled={!state.selectedSourceBone || !state.selectedTargetBone}
            onClick={() => animationEngine.snapSelectedSourceToTarget()}
            title="Move o esqueleto de origem para o osso de origem selecionado coincidir com o destino"
          >
            Snap selecionados
          </button>
        </div>
        <p className="hint">
          O alinhamento é não destrutivo: serve para visualizar e mapear os ossos; o GLB
          exportado mantém o modelo alvo original.
        </p>
        {state.targetBones.length > 0 && (
          <>
            <label className="switch anim-ghost-toggle">
              <input
                type="checkbox"
                checked={state.showTargetSkeleton}
                onChange={(event) =>
                  animationEngine.setShowTargetSkeleton(event.target.checked)
                }
              />
              <span className="track" />
              <span className="switch-text">
                <span className="switch-title">Mostrar esqueleto do alvo</span>
                <span className="switch-help">Exibe os ossos do modelo para clicar e mapear.</span>
              </span>
            </label>
            <AdjustControls kind="target" adjust={state.targetAdjust} />
          </>
        )}
        {state.sourceBones.length > 0 && (
          <>
            <label className="switch anim-ghost-toggle">
              <input
                type="checkbox"
                checked={state.showSourceGhost}
                onChange={(event) => animationEngine.setShowSourceGhost(event.target.checked)}
              />
              <span className="track" />
              <span className="switch-text">
                <span className="switch-title">Mostrar esqueleto da origem</span>
                <span className="switch-help">
                  Esqueleto ciano em repouso para alinhar visualmente os ossos.
                </span>
              </span>
            </label>
            <label className="switch anim-ghost-toggle">
              <input
                type="checkbox"
                checked={state.showMappingLines}
                onChange={(event) => animationEngine.setShowMappingLines(event.target.checked)}
              />
              <span className="track" />
              <span className="switch-text">
                <span className="switch-title">Linhas de correspondência</span>
                <span className="switch-help">
                  Liga cada osso de origem ao seu destino mapeado no viewport.
                </span>
              </span>
            </label>
            <AdjustControls kind="source" adjust={state.sourceAdjust} />
          </>
        )}
      </div>
    </Collapsible>
  );
}
