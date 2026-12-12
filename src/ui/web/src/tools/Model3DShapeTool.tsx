import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

/** Shape 3D — apenas shape, shape + textura ou shape + textura integrada. */
export function Model3DShapeTool() {
  const tool = useTool("model3d.shape");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const mode = String(getValue(tool.id, "mode") || "staged");
  const usesTexture = mode !== "shape";

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label="Imagem de entrada" />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />

      <div className="field">
        <span className="field-label">Modo</span>
        <div className="segmented">
          {(fields.mode?.options || []).map((option) => (
            <button
              key={option}
              type="button"
              className={mode === option ? "active" : ""}
              onClick={() => setValue(tool.id, "mode", option)}
            >
              {fields.mode?.optionLabels?.[option] ?? option}
            </button>
          ))}
        </div>
      </div>

      <p className="hint" style={{ marginTop: -6 }}>
        {mode === "shape"
          ? "Gera só a malha e preserva state.pt para texturizar depois na aba Textura 3D."
          : mode === "staged"
            ? "Gera o shape e depois a textura usando o state salvo. As etapas ficam preservadas."
            : "Executa a pipeline integrada em uma passada. Não preserva shape/state para retexturizar."}
      </p>

      <SettingsCard title="Shape">
        <div className="field-row">
          <FieldRenderer
            field={fields.pipeline}
            value={getValue(tool.id, "pipeline")}
            onChange={(value) => setValue(tool.id, "pipeline", value)}
          />
          <FieldRenderer
            field={fields.seed}
            toolId={tool.id}
            value={getValue(tool.id, "seed")}
            onChange={(value) => setValue(tool.id, "seed", value)}
          />
        </div>
        <div className="field-row">
          <FieldRenderer
            field={fields.steps}
            value={getValue(tool.id, "steps")}
            onChange={(value) => setValue(tool.id, "steps", value)}
          />
        </div>
      </SettingsCard>

      {usesTexture && (
        <SettingsCard title={mode === "integrated" ? "Textura integrada" : "Textura"}>
          <div className="field-row">
            <FieldRenderer
              field={fields.texture_size}
              value={getValue(tool.id, "texture_size")}
              onChange={(value) => setValue(tool.id, "texture_size", value)}
            />
            {mode === "integrated" ? (
              <FieldRenderer
                field={fields.decimation}
                value={getValue(tool.id, "decimation")}
                onChange={(value) => setValue(tool.id, "decimation", value)}
              />
            ) : (
              <FieldRenderer
                field={fields.faces}
                value={getValue(tool.id, "faces")}
                onChange={(value) => setValue(tool.id, "faces", value)}
              />
            )}
          </div>
        </SettingsCard>
      )}

      {usesTexture && <AdvancedSettings tool={tool} />}
    </>
  );
}
