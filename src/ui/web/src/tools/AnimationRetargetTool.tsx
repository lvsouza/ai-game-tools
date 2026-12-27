import { useWorkspace, useTool } from "../state/store";
import { FormPair, FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function AnimationRetargetTool() {
  const tool = useTool("animation.retarget");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.target} label={t("Rigged model")} />
      <CanvasSourceButton toolId={tool.id} field={fields.target} types={["model"]} />
      <UploadArea toolId={tool.id} field={fields.source} label={t("Source animation")} />
      <p className="hint">
        {t(
          "Use a file with clips or provide catalog IDs (e.g. horse/walk, human/idle). For scripts, use aigametools.animation.retarget(...)."
        )}
      </p>

      <FormSection title="Retarget">
        <FieldRenderer
          field={fields.catalog}
          value={getValue(tool.id, "catalog")}
          onChange={(value) => setValue(tool.id, "catalog", value)}
        />
        <FormPair>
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
        </FormPair>
        <FieldRenderer
          field={fields.root_motion}
          value={getValue(tool.id, "root_motion")}
          onChange={(value) => setValue(tool.id, "root_motion", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
