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
  const mode = String(getValue(tool.id, "mode") || "preserve");

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.mesh} label={t("Input mesh")} />
      <CanvasSourceButton toolId={tool.id} field={fields.mesh} types={["model"]} />
      <p className="hint">
        {mode === "preserve"
          ? t(
              "Preserves UV, materials, rig and animation. Legitimate open meshes stay open; the report shows the status."
            )
          : t(
              "Voxel remesh guarantees a closed solid, but discards UV, rig and animation. Use it for static props."
            )}
      </p>

      <FormSection title={t("Cleanup")}>
        <FieldRenderer
          field={fields.mode}
          value={getValue(tool.id, "mode")}
          onChange={(value) => setValue(tool.id, "mode", value)}
        />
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
