import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function ReattachTool() {
  const tool = useTool("mesh.reattach");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.source} label={t("Source (with data)")} />
      <CanvasSourceButton toolId={tool.id} field={fields.source} types={["model"]} />
      <UploadArea toolId={tool.id} field={fields.target} label={t("Target (new topology)")} />
      <CanvasSourceButton toolId={tool.id} field={fields.target} types={["model"]} />
      <p className="hint">
        {t(
          "Transfers the source texture, skin weights and animation to the target mesh. Use it after retopology or repair to keep the earlier stages working."
        )}
      </p>

      <FormSection title={t("Transfer")}>
        <FieldRenderer
          field={fields.weights}
          toolId={tool.id}
          value={getValue(tool.id, "weights")}
          onChange={(value) => setValue(tool.id, "weights", value)}
        />
        <FieldRenderer
          field={fields.texture}
          toolId={tool.id}
          value={getValue(tool.id, "texture")}
          onChange={(value) => setValue(tool.id, "texture", value)}
        />
        <FieldRenderer
          field={fields.animation}
          toolId={tool.id}
          value={getValue(tool.id, "animation")}
          onChange={(value) => setValue(tool.id, "animation", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
