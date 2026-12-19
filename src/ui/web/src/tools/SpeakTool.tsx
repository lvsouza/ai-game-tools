import { useWorkspace, useTool } from "../state/store";
import { FormPair, FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { PromptTextarea } from "../components/PromptTextarea";
import { AdvancedSettings } from "../components/AdvancedSettings";

export function SpeakTool() {
  const tool = useTool("audio.speak");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <PromptTextarea
        toolId={tool.id}
        field={fields.text}
        value={(getValue(tool.id, "text") as string) || ""}
        onChange={(value) => setValue(tool.id, "text", value)}
        counter
      />

      <FormSection title={t("Voice")}>
        <FormPair>
          <FieldRenderer
            field={fields.language}
            value={getValue(tool.id, "language")}
            onChange={(value) => setValue(tool.id, "language", value)}
          />
          <FieldRenderer
            field={fields.voice}
            value={getValue(tool.id, "voice")}
            onChange={(value) => setValue(tool.id, "voice", value)}
          />
        </FormPair>
        <FieldRenderer
          field={fields.length_scale}
          value={getValue(tool.id, "length_scale")}
          onChange={(value) => setValue(tool.id, "length_scale", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
