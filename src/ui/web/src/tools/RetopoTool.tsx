import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function RetopoTool() {
  const tool = useTool("mesh.retopo");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.mesh} label={t("Input mesh")} />
      <CanvasSourceButton toolId={tool.id} field={fields.mesh} types={["model"]} />
      <p className="hint">
        {t(
          "Rebuilds the topology as quads with QuadriFlow. Drops rig, UV and animation; unwraps new UVs at the end."
        )}
      </p>

      <FormSection title={t("Retopology")}>
        <FieldRenderer
          field={fields.target_faces}
          toolId={tool.id}
          value={getValue(tool.id, "target_faces")}
          onChange={(value) => setValue(tool.id, "target_faces", value)}
        />
        <FieldRenderer
          field={fields.project}
          toolId={tool.id}
          value={getValue(tool.id, "project")}
          onChange={(value) => setValue(tool.id, "project", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
