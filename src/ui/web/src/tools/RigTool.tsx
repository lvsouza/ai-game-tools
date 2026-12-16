import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function RigTool() {
  const tool = useTool("rig.create");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.input} preview label="Malha de entrada" />
      <CanvasSourceButton toolId={tool.id} field={fields.input} types={["model"]} />
      <p className="hint">
        Formatos aceitos: .glb, .gltf, .obj, .fbx. Gere a textura antes de rigar para preservá-la;
        o rig transfere textura/escala do GLB de entrada.
      </p>

      <FormSection title="Preparação">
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
