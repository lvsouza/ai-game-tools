import { useWorkspace, useTool } from "../state/store";
import { FormPair, FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function ArdyTool() {
  const tool = useTool("animation.ardy");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.target} preview label={t("Rigged model")} />
      <CanvasSourceButton toolId={tool.id} field={fields.target} types={["model"]} />
      <FieldRenderer
        field={fields.prompt}
        toolId={tool.id}
        value={getValue(tool.id, "prompt")}
        onChange={(value) => setValue(tool.id, "prompt", value)}
      />
      <p className="hint">
        {t(
          "ARDY generates the motion from text and retargets it onto your rig. On 8 GB cards the text encoder runs on the CPU (low-vram profile). The equivalent CLI is: aigametools animation ardy."
        )}
      </p>

      <FormSection title={t("Motion")}>
        <FormPair>
          <FieldRenderer
            field={fields.model}
            toolId={tool.id}
            value={getValue(tool.id, "model")}
            onChange={(value) => setValue(tool.id, "model", value)}
          />
          <FieldRenderer
            field={fields.duration}
            toolId={tool.id}
            value={getValue(tool.id, "duration")}
            onChange={(value) => setValue(tool.id, "duration", value)}
          />
        </FormPair>
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
