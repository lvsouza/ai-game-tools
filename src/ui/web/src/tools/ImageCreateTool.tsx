import { useWorkspace, useTool } from "../state/store";
import { SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";

/** Criar imagem — configuração da geração (FLUX.2 Klein 4B). */
export function ImageCreateTool() {
  const tool = useTool("image.create");
  const { getValue, setValue, formLocked, formRestoring } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const aspectValue = getValue(tool.id, "aspect");
  const locked = formLocked || formRestoring;

  return (
    <>
      <PromptEditor
        field={fields.prompt}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />

      <SettingsCard title="Formato da geração">
        <div className="field">
          <span className="field-label">Proporção</span>
          <div className="segmented">
            {(fields.aspect?.options || []).map((option) => (
              <button
                key={option}
                type="button"
                className={aspectValue === option ? "active" : ""}
                disabled={locked}
                onClick={() => {
                  if (!locked) setValue(tool.id, "aspect", aspectValue === option ? "" : option);
                }}
              >
                {option}
              </button>
            ))}
          </div>
        </div>
        <div className="field-row">
          <FieldRenderer
            field={fields.preset}
            value={getValue(tool.id, "preset")}
            onChange={(value) => setValue(tool.id, "preset", value)}
          />
          <FieldRenderer
            field={fields.batch}
            value={getValue(tool.id, "batch")}
            onChange={(value) => setValue(tool.id, "batch", value)}
          />
        </div>
      </SettingsCard>

      <SettingsCard title="Direção artística">
        <PromptEditor
          field={{ ...fields.negative, label: "Negative prompt (o que evitar)" }}
          value={(getValue(tool.id, "negative") as string) || ""}
          onChange={(value) => setValue(tool.id, "negative", value)}
          minRows={2}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
    </>
  );
}
