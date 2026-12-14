import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

/** Geração de LODs (GLB + lods.json) com Blender headless. */
export function MeshLodTool() {
  const tool = useTool("mesh.lod");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const method = String(getValue(tool.id, "method") || "ratio");
  const preset = String(getValue(tool.id, "preset") || "desktop");

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.mesh} label="Malha de entrada" />
      <CanvasSourceButton toolId={tool.id} field={fields.mesh} types={["model"]} />
      <p className="hint" style={{ marginTop: -6 }}>
        Gera LOD0 (malha limpa) + níveis reduzidos, `lods.json` e normal maps assados do LOD0.
        O `-o` da CLI é o LOD0; os demais ficam ao lado.
      </p>

      <SettingsCard title="LODs">
        <div className="field-row">
          <FieldRenderer
            field={fields.levels}
            toolId={tool.id}
            value={getValue(tool.id, "levels")}
            onChange={(value) => setValue(tool.id, "levels", value)}
          />
          <FieldRenderer
            field={fields.preset}
            value={getValue(tool.id, "preset")}
            onChange={(value) => setValue(tool.id, "preset", value)}
          />
        </div>
        <FieldRenderer
          field={fields.method}
          value={getValue(tool.id, "method")}
          onChange={(value) => setValue(tool.id, "method", value)}
        />
        {method === "faces" ? (
          <FieldRenderer
            field={fields.faces}
            value={getValue(tool.id, "faces")}
            onChange={(value) => setValue(tool.id, "faces", value)}
          />
        ) : (
          <FieldRenderer
            field={fields.ratios}
            value={getValue(tool.id, "ratios")}
            onChange={(value) => setValue(tool.id, "ratios", value)}
          />
        )}
        <p className="hint" style={{ marginTop: -6 }}>
          {preset === "custom"
            ? "Custom: preencha os ratios ou as faces alvo."
            : `Preset ${preset}: ratios padrão são usados quando os campos estão vazios.`}
        </p>
        <FieldRenderer
          field={fields.bake_normals}
          value={getValue(tool.id, "bake_normals")}
          onChange={(value) => setValue(tool.id, "bake_normals", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
