import { useWorkspace, useTool } from "../state/store";
import { ToolShell, SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { GenerateBar } from "../components/GenerateBar";
import { AudioPlayer } from "../components/AudioPlayer";
import { FallbackArtifacts } from "../components/ArtifactViews";
import type { Artifact, JobSnapshot } from "../types";

/** Sound Effect — criação de efeitos sonoros com MOSS SoundEffect. */
export function SoundEffectTool() {
  const tool = useTool("audio.effect");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <ToolShell
      toolId="audio.effect"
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
        field={{ ...fields.prompt, label: "Descreva o efeito sonoro" }}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />
      <p className="hint" style={{ marginTop: -6 }}>
        Prompts em inglês ou chinês descrevem melhor o efeito desejado. Ex.: "heavy rain on a tent,
        distant thunder".
      </p>

      <SettingsCard title="Efeito">
        <FieldRenderer
          field={fields.seconds}
          value={getValue(tool.id, "seconds")}
          onChange={(value) => setValue(tool.id, "seconds", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
      <GenerateBar toolId={tool.id} />
    </ToolShell>
  );
}
