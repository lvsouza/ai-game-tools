import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function AnimationRetargetTool() {
  const tool = useTool("animation.retarget");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.target} label="Modelo rigado" />
      <CanvasSourceButton toolId={tool.id} field={fields.target} types={["model"]} />
      <UploadArea toolId={tool.id} field={fields.source} label="Animação de origem" />
      <p className="hint" style={{ marginTop: -6 }}>
        Use um arquivo com clipes ou informe IDs do catálogo (ex.: horse/walk, human/idle).
        A CLI equivalente é: aigametools animation create.
      </p>

      <SettingsCard title="Retarget">
        <FieldRenderer
          field={fields.catalog}
          value={getValue(tool.id, "catalog")}
          onChange={(value) => setValue(tool.id, "catalog", value)}
        />
        <div className="field-row">
          <FieldRenderer
            field={fields.mode}
            value={getValue(tool.id, "mode")}
            onChange={(value) => setValue(tool.id, "mode", value)}
          />
          <FieldRenderer
            field={fields.map}
            value={getValue(tool.id, "map")}
            onChange={(value) => setValue(tool.id, "map", value)}
          />
        </div>
        <FieldRenderer
          field={fields.root_motion}
          value={getValue(tool.id, "root_motion")}
          onChange={(value) => setValue(tool.id, "root_motion", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
