import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

/** Imagem para 3D — configuração da geração (TRELLIS.2). */
export function Model3DTool() {
  const tool = useTool("model3d.create");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label="Imagem de entrada" />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />
      <p className="hint" style={{ marginTop: -6 }}>
        Modo rápido: gera o GLB texturizado em uma passada, sem salvar shape/state. Para escolher
        shape sem textura ou retexturizar depois, use Shape 3D.
      </p>

      <SettingsCard title="Geração 3D">
        <div className="field-row">
          <FieldRenderer
            field={fields.pipeline}
            value={getValue(tool.id, "pipeline")}
            onChange={(value) => setValue(tool.id, "pipeline", value)}
          />
          <FieldRenderer
            field={fields.texture_size}
            value={getValue(tool.id, "texture_size")}
            onChange={(value) => setValue(tool.id, "texture_size", value)}
          />
        </div>
        <div className="field-row">
          <FieldRenderer
            field={fields.steps}
            value={getValue(tool.id, "steps")}
            onChange={(value) => setValue(tool.id, "steps", value)}
          />
          <FieldRenderer
            field={fields.decimation}
            value={getValue(tool.id, "decimation")}
            onChange={(value) => setValue(tool.id, "decimation", value)}
          />
        </div>
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
