import { useWorkspace, useTool } from "../state/store";
import { ToolShell, SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { GenerateBar } from "../components/GenerateBar";
import { UploadArea } from "../components/UploadArea";
import { FallbackArtifacts } from "../components/ArtifactViews";
import type { Artifact, JobSnapshot } from "../types";

/** Imagem para 3D — geração de GLB texturizado com TRELLIS.2. */
export function Model3DTool() {
  const tool = useTool("model3d.create");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  const renderArtifacts = (artifacts: Artifact[], _job: JobSnapshot) => {
    const models = artifacts.filter((item) => item.type === "model");
    const previews = artifacts.filter((item) => item.type === "image");
    const rest = artifacts.filter((item) => item.type !== "model" && item.type !== "image");
    return (
      <>
        <FallbackArtifacts artifacts={models} />
        {previews.length > 0 && (
          <>
            <span className="section-title">Prévias renderizadas</span>
            <div className="gallery-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(120px, 1fr))" }}>
              {previews.map((artifact) => (
                <a key={artifact.url} className="gallery-thumb" href={artifact.url} target="_blank" rel="noopener">
                  <img src={artifact.url} alt={artifact.name} loading="lazy" />
                </a>
              ))}
            </div>
          </>
        )}
        <FallbackArtifacts artifacts={rest} />
      </>
    );
  };

  return (
    <ToolShell toolId="model3d.create" renderArtifacts={renderArtifacts}>
      <UploadArea toolId={tool.id} field={fields.image} preview label="Imagem de entrada" />
      <p className="hint" style={{ marginTop: -6 }}>
        Uma imagem clara do objeto (fundo simples) gera o melhor modelo. O GLB sai texturizado e
        pode ser inspecionado ao lado.
      </p>

      <SettingsCard title="Geração 3D">
        <div className="field-row">
          <FieldRenderer
            field={fields.pipeline}
            value={getValue(tool.id, "pipeline")}
            onChange={(value) => setValue(tool.id, "pipeline", value)}
          />
          <FieldRenderer
            field={fields.texture_size}
            value={getValue(tool.id, "texture_size")}
            onChange={(value) => setValue(tool.id, "texture_size", value)}
          />
        </div>
        <div className="field-row">
          <FieldRenderer
            field={fields.steps}
            value={getValue(tool.id, "steps")}
            onChange={(value) => setValue(tool.id, "steps", value)}
          />
          <FieldRenderer
            field={fields.decimation}
            value={getValue(tool.id, "decimation")}
            onChange={(value) => setValue(tool.id, "decimation", value)}
          />
        </div>
      </SettingsCard>

      <AdvancedSettings tool={tool} />
      <GenerateBar toolId={tool.id} />
    </ToolShell>
  );
}
