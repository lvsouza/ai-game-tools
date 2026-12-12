import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

/** Rig de malha — configuração do rigging (SkinTokens). */
export function RigTool() {
  const tool = useTool("rig.create");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.input} preview label="Malha de entrada" />
      <CanvasSourceButton toolId={tool.id} field={fields.input} types={["model"]} />
      <p className="hint" style={{ marginTop: -6 }}>
        Formatos aceitos: .glb, .gltf, .obj, .fbx. Gere a textura antes de rigar para preservá-la;
        o rig transfere textura/escala do GLB de entrada.
      </p>

      <SettingsCard title="Preparação">
        <FieldRenderer
          field={fields.use_skeleton}
          value={getValue(tool.id, "use_skeleton")}
          onChange={(value) => setValue(tool.id, "use_skeleton", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
