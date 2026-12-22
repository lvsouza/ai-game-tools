import { useWorkspace, useTool } from "../state/store";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function InspectTool() {
  const tool = useTool("mesh.inspect");
  const { t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.mesh} label={t("Input mesh")} />
      <CanvasSourceButton toolId={tool.id} field={fields.mesh} types={["model"]} />
      <p className="hint">
        {t(
          "Read-only report: faces, vertices, watertight, boundary/non-manifold edges, components, rig and animations."
        )}
      </p>
    </>
  );
}
