import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function MeshPostprocessTool() {
  const tool = useTool("mesh.postprocess");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.mesh} label={t("Input mesh")} />
      <CanvasSourceButton toolId={tool.id} field={fields.mesh} types={["model"]} />
      <p className="hint">
        {t(
          "Repairs, fills holes and simplifies the mesh with CuMesh on the GPU. It works on geometry only: run it before texturing/rigging, or reattach the data afterwards."
        )}
      </p>

      <FormSection title={t("Repair")}>
        <FieldRenderer
          field={fields.repair}
          toolId={tool.id}
          value={getValue(tool.id, "repair")}
          onChange={(value) => setValue(tool.id, "repair", value)}
        />
        <FieldRenderer
          field={fields.fill_holes}
          toolId={tool.id}
          value={getValue(tool.id, "fill_holes")}
          onChange={(value) => setValue(tool.id, "fill_holes", value)}
        />
        <FieldRenderer
          field={fields.simplify}
          toolId={tool.id}
          value={getValue(tool.id, "simplify")}
          onChange={(value) => setValue(tool.id, "simplify", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
