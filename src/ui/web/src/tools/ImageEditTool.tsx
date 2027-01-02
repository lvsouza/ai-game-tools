import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { PromptTextarea } from "../components/PromptTextarea";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";
import { MultiUploadArea } from "../components/MultiUploadArea";

export function ImageEditTool() {
  const tool = useTool("image.edit");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.ref_image} preview label={t("Original image (image 1)")} />
      <CanvasSourceButton toolId={tool.id} field={fields.ref_image} types={["image"]} />
      {fields.ref_images && (
        <MultiUploadArea
          toolId={tool.id}
          field={fields.ref_images}
          startIndex={2}
          promptField="prompt"
        />
      )}

      <PromptTextarea
        toolId={tool.id}
        field={fields.prompt}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />

      <FormSection title={t("Edit")}>
        <FieldRenderer
          field={fields.strength}
          value={getValue(tool.id, "strength")}
          onChange={(value) => setValue(tool.id, "strength", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
