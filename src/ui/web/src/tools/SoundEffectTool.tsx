import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";

/** Sound Effect — configuração de efeitos sonoros (MOSS SoundEffect). */
export function SoundEffectTool() {
  const tool = useTool("audio.effect");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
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
    </>
  );
}
