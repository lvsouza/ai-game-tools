import { useWorkspace, useTool } from "../state/store";
import { ToolShell, SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { GenerateBar } from "../components/GenerateBar";
import { AudioPlayer } from "../components/AudioPlayer";
import { FallbackArtifacts } from "../components/ArtifactViews";
import type { Artifact, JobSnapshot } from "../types";

/** Música — estúdio musical com ACE-Step. */
export function MusicTool() {
  const tool = useTool("audio.music");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <ToolShell
      toolId="audio.music"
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
      <GenerateBar toolId={tool.id} />
    </ToolShell>
  );
}
