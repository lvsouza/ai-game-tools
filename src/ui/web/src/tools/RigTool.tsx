import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function RigTool() {
  const tool = useTool("rig.create");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.input} preview label={t("Input mesh")} />
      <CanvasSourceButton toolId={tool.id} field={fields.input} types={["model"]} />
      <p className="hint">
        {t(
          "Accepted formats: .glb, .gltf, .obj, .fbx. Generate the texture before rigging to preserve it; the rig transfers texture/scale from the input GLB."
        )}
      </p>

      <FormSection title={t("Preparation")}>
        <FieldRenderer
          field={fields.use_skeleton}
          value={getValue(tool.id, "use_skeleton")}
          onChange={(value) => setValue(tool.id, "use_skeleton", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
