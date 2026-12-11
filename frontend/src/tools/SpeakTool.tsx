import { useWorkspace, useTool } from "../state/store";
import { ToolShell, SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { GenerateBar } from "../components/GenerateBar";
import { AudioPlayer } from "../components/AudioPlayer";
import { FallbackArtifacts } from "../components/ArtifactViews";
import type { Artifact, JobSnapshot } from "../types";

/** Falar (TTS) — pequeno estúdio de voz com Piper. */
export function SpeakTool() {
  const tool = useTool("audio.speak");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <ToolShell
      toolId="audio.speak"
      renderArtifacts={(artifacts: Artifact[], _job: JobSnapshot) => {
        const audio = artifacts.filter((item) => item.type === "audio");
        const rest = artifacts.filter((item) => item.type !== "audio");
        return (
          <>
            <div className="audio-list">
              {audio.map((artifact, index) => (
                <AudioPlayer key={artifact.url} artifact={artifact} index={audio.length > 1 ? index + 1 : undefined} />
              ))}
            </div>
            <FallbackArtifacts artifacts={rest} />
          </>
        );
      }}
    >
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
      <GenerateBar toolId={tool.id} />
    </ToolShell>
  );
}
