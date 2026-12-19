import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { PromptTextarea } from "../components/PromptTextarea";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";

export function MusicTool() {
  const tool = useTool("audio.music");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  return (
    <>
      <PromptTextarea
        toolId={tool.id}
        field={fields.prompt}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />

      <PromptTextarea
        toolId={tool.id}
        field={fields.lyrics}
        value={(getValue(tool.id, "lyrics") as string) || ""}
        onChange={(value) => setValue(tool.id, "lyrics", value)}
        minRows={3}
      />

      <FormSection title={t("Music reference")}>
        <UploadArea toolId={tool.id} field={fields.reference_audio} compact label={t("Reference audio")} />
        <p className="hint">
          {t(
            "The composition follows the style/rhythm of the reference audio (sent from Speak or Sound Effect, or chosen here)."
          )}
        </p>
      </FormSection>

      <FormSection title={t("Composition")}>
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
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
