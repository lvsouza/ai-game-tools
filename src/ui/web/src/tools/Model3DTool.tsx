import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function Model3DTool() {
  const tool = useTool("model3d.create");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label="Imagem de entrada" />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />
      <p className="hint">
        Modo rápido: gera o GLB texturizado em uma passada, sem salvar shape/state. Para escolher
        shape sem textura ou retexturar depois, use Shape 3D.
      </p>

      <FormSection title="Geração 3D">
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
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
