import { useWorkspace, useTool } from "../state/store";
import { ToolShell, SettingsCard } from "../components/ToolShell";
import { PromptEditor, FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { GenerateBar } from "../components/GenerateBar";
import { UploadArea } from "../components/UploadArea";
import { CompareSlider } from "../components/CompareSlider";
import { ImageArtifact } from "../components/ImageViewer";
import { FallbackArtifacts } from "../components/ArtifactViews";
import type { Artifact, JobSnapshot } from "../types";

/** Editar imagem — edição visual com comparação antes/depois. */
export function ImageEditTool() {
  const tool = useTool("image.edit");
  const { getValue, setValue, getFile } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  const renderArtifacts = (artifacts: Artifact[], _job: JobSnapshot) => {
    const images = artifacts.filter((item) => item.type === "image");
    const rest = artifacts.filter((item) => item.type !== "image");
    const result = images[0];
    const original = getFile(tool.id, "ref_image")?.blobUrl;

    return (
      <>
        {result && original && <CompareSlider beforeUrl={original} afterUrl={result.url} />}
        {result && original && (
          <div style={{ display: "flex", gap: 8 }}>
            <a className="btn subtle small" href={`${result.url}?download=1`} download>
              Baixar resultado
            </a>
          </div>
        )}
        {result && !original && (
          <>
            <ImageArtifact artifact={result} />
            <p className="hint">Dica: carregue uma imagem nova para ver a comparação antes/depois.</p>
          </>
        )}
        {!result && <FallbackArtifacts artifacts={images} />}
        <FallbackArtifacts artifacts={rest} />
      </>
    );
  };

  return (
    <ToolShell toolId="image.edit" narrowLeft renderArtifacts={renderArtifacts}>
      <UploadArea toolId={tool.id} field={fields.ref_image} preview label="Imagem original" />

      <PromptEditor
        field={fields.prompt}
        value={(getValue(tool.id, "prompt") as string) || ""}
        onChange={(value) => setValue(tool.id, "prompt", value)}
        counter
      />

      <SettingsCard title="Edição">
        <FieldRenderer
          field={fields.strength}
          value={getValue(tool.id, "strength")}
          onChange={(value) => setValue(tool.id, "strength", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
      <GenerateBar toolId={tool.id} />
    </ToolShell>
  );
}
