import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

/** Limpeza/watertight de uma malha GLB com Blender headless. */
export function MeshCleanupTool() {
  const tool = useTool("mesh.cleanup");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const mode = String(getValue(tool.id, "mode") || "preserve");

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.mesh} label="Malha de entrada" />
      <CanvasSourceButton toolId={tool.id} field={fields.mesh} types={["model"]} />
      <p className="hint" style={{ marginTop: -6 }}>
        {mode === "preserve"
          ? "Preserva UV, materiais, rig e animação. Malhas abertas legítimas continuam abertas; o relatório informa o status."
          : "Voxel remesh garante um sólido fechado, mas descarta UV, rig e animação. Use para props estáticos."}
      </p>

      <SettingsCard title="Limpeza">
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
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
