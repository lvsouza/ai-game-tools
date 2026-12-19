import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { PromptTextarea } from "../components/PromptTextarea";
import { AdvancedSettings } from "../components/AdvancedSettings";

export function SoundEffectTool() {
  const tool = useTool("audio.effect");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <PromptTextarea
        toolId={tool.id}
        field={{ ...fields.prompt, label: t("Describe the sound effect") }}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />
      <p className="hint">
        {t(
          "Prompts in English or Chinese describe the desired effect best. E.g. \"heavy rain on a tent, distant thunder\"."
        )}
      </p>

      <FormSection title={t("Effect")}>
        <FieldRenderer
          field={fields.seconds}
          value={getValue(tool.id, "seconds")}
          onChange={(value) => setValue(tool.id, "seconds", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
