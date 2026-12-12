import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";

/** Música — configuração de composição (ACE-Step). */
export function MusicTool() {
  const tool = useTool("audio.music");
  const { getValue, setValue, getFile } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const hasReference = !!getFile(tool.id, "reference_audio");

  return (
    <>
      <PromptEditor
        field={fields.prompt}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />

      <PromptEditor
        field={fields.lyrics}
        value={(getValue(tool.id, "lyrics") as string) || ""}
        onChange={(value) => setValue(tool.id, "lyrics", value)}
        minRows={3}
      />

      {hasReference && (
        <SettingsCard title="Referência musical">
          <UploadArea toolId={tool.id} field={fields.reference_audio} compact label="Áudio de referência" />
          <p className="hint" style={{ marginTop: -6 }}>
            A composição segue o estilo/ritmo do áudio de referência (enviado de Falar ou Sound
            Effect, ou escolhido aqui).
          </p>
        </SettingsCard>
      )}

      <SettingsCard title="Composição">
        <div className="field-row">
          <FieldRenderer
            field={fields.duration}
            value={getValue(tool.id, "duration")}
            onChange={(value) => setValue(tool.id, "duration", value)}
          />
          <FieldRenderer
            field={fields.count}
            value={getValue(tool.id, "count")}
            onChange={(value) => setValue(tool.id, "count", value)}
          />
        </div>
        <div className="field-row">
          <FieldRenderer
            field={fields.instrumental}
            value={getValue(tool.id, "instrumental")}
            onChange={(value) => setValue(tool.id, "instrumental", value)}
          />
          <FieldRenderer
            field={fields.format}
            value={getValue(tool.id, "format")}
            onChange={(value) => setValue(tool.id, "format", value)}
          />
        </div>
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
