import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function Model3DTool() {
  const tool = useTool("model3d.create");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label={t("Input image")} />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />
      <p className="hint">
        {t(
          "Quick mode: generates the textured GLB in one pass without saving shape/state. To choose a shape without texture or retexture later, use Shape 3D."
        )}
      </p>

      <FormSection title={t("3D generation")}>
        {fields.work_profile && (
          <FieldRenderer
            field={fields.work_profile}
            value={getValue(tool.id, "work_profile")}
            onChange={(value) => setValue(tool.id, "work_profile", value)}
          />
        )}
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
