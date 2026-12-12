import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

/** Editar imagem — configuração da edição com comparação antes/depois. */
export function ImageEditTool() {
  const tool = useTool("image.edit");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.ref_image} preview label="Imagem original" />
      <CanvasSourceButton toolId={tool.id} field={fields.ref_image} types={["image"]} />

      <PromptEditor
        field={fields.prompt}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />

      <SettingsCard title="Edição">
        <FieldRenderer
          field={fields.strength}
          value={getValue(tool.id, "strength")}
          onChange={(value) => setValue(tool.id, "strength", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
