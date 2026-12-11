import { useWorkspace, useTool } from "../state/store";
import { ToolShell, SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { GenerateBar } from "../components/GenerateBar";
import { ImageResultView, useArtifactAsReference } from "../components/ArtifactViews";
import type { Artifact, JobSnapshot } from "../types";

/** Criar imagem — experiência visual com FLUX.2 Klein 4B. */
export function ImageCreateTool() {
  const tool = useTool("image.create");
  const { getValue, setValue } = useWorkspace();
  const useAsReference = useArtifactAsReference();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const aspectValue = getValue(tool.id, "aspect");

  const sendToEdit = (artifact: Artifact) => void useAsReference(artifact, "image.edit", "ref_image");
  const sendTo3D = (artifact: Artifact) => void useAsReference(artifact, "model3d.create", "image");

  const renderArtifacts = (artifacts: Artifact[], _job: JobSnapshot) => (
    <ImageResultView
      artifacts={artifacts}
      referenceActions={[
        { label: "Usar como referência em Editar imagem", run: sendToEdit },
        { label: "Usar como entrada em Imagem para 3D", run: sendTo3D },
      ]}
    />
  );

  return (
    <ToolShell toolId="image.create" renderArtifacts={renderArtifacts}>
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
                onClick={() => setValue(tool.id, "aspect", aspectValue === option ? "" : option)}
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
      <GenerateBar toolId={tool.id} />
    </ToolShell>
  );
}
