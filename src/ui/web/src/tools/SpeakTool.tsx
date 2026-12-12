import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";

/** Falar (TTS) — configuração do estúdio de voz (Piper). */
export function SpeakTool() {
  const tool = useTool("audio.speak");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <PromptEditor
        field={fields.text}
        value={(getValue(tool.id, "text") as string) || ""}
        onChange={(value) => setValue(tool.id, "text", value)}
        counter
      />

      <SettingsCard title="Voz">
        <div className="field-row">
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
        </div>
        <FieldRenderer
          field={fields.length_scale}
          value={getValue(tool.id, "length_scale")}
          onChange={(value) => setValue(tool.id, "length_scale", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
