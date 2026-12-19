import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { PromptTextarea } from "../components/PromptTextarea";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { FormField, SegmentedControl } from "../components/FormControls";

export function ImageCreateTool() {
  const tool = useTool("image.create");
  const { getValue, setValue, formRestoring, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const aspectValue = String(getValue(tool.id, "aspect") || "");
  const locked = formRestoring;

  return (
    <>
      <PromptTextarea
        toolId={tool.id}
        field={fields.prompt}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />

      <FormSection title={t("Generation format")}>
        <FormField label={t("Aspect ratio")} htmlFor={false}>
          <SegmentedControl
            options={(fields.aspect?.options || []).map((option) => ({
              value: option,
              label: option,
            }))}
            value={aspectValue}
            disabled={locked}
            ariaLabel={t("Aspect ratio")}
            onChange={(option) => {
              if (!locked) setValue(tool.id, "aspect", aspectValue === option ? "" : option);
            }}
          />
        </FormField>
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
      </FormSection>

      <FormSection title={t("Art direction")}>
        <PromptTextarea
          toolId={tool.id}
          field={{ ...fields.negative, label: t("Negative prompt (what to avoid)") }}
          value={(getValue(tool.id, "negative") as string) || ""}
          onChange={(value) => setValue(tool.id, "negative", value)}
          minRows={2}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}
