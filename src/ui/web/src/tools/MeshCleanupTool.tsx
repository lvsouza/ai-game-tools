import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function MeshCleanupTool() {
  const tool = useTool("mesh.cleanup");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.mesh} label={t("Input mesh")} />
      <CanvasSourceButton toolId={tool.id} field={fields.mesh} types={["model"]} />
      <p className="hint">
        {t(
          "Preserves UV, materials, rig and animation. Legitimate open meshes stay open; the report shows the status."
        )}
      </p>

      <FormSection title={t("Cleanup")}>
        <FieldRenderer
          field={fields.target_faces}
          toolId={tool.id}
          value={getValue(tool.id, "target_faces")}
          onChange={(value) => setValue(tool.id, "target_faces", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
