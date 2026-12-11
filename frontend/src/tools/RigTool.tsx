import { useWorkspace, useTool } from "../state/store";
import { ToolShell, SettingsCard } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { GenerateBar } from "../components/GenerateBar";
import { UploadArea } from "../components/UploadArea";
import { FallbackArtifacts } from "../components/ArtifactViews";
import type { Artifact, JobSnapshot } from "../types";

/** Rig de malha — esqueleto + skin com SkinTokens. */
export function RigTool() {
  const tool = useTool("rig.create");
  const { getValue, setValue } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  const renderArtifacts = (artifacts: Artifact[], _job: JobSnapshot) => (
    <FallbackArtifacts artifacts={artifacts} skeleton />
  );

  return (
    <ToolShell toolId="rig.create" renderArtifacts={renderArtifacts}>
      <UploadArea toolId={tool.id} field={fields.input} preview label="Malha de entrada" />
      <p className="hint" style={{ marginTop: -6 }}>
        Formatos aceitos: .glb, .gltf, .obj, .fbx. Após processar, o modelo aparece ao lado — use o
        botão de esqueleto para inspecionar o rig.
      </p>

      <SettingsCard title="Preparação">
        <FieldRenderer
          field={fields.use_skeleton}
          value={getValue(tool.id, "use_skeleton")}
          onChange={(value) => setValue(tool.id, "use_skeleton", value)}
        />
      </SettingsCard>

      <AdvancedSettings tool={tool} />
      <GenerateBar toolId={tool.id} />
    </ToolShell>
  );
}
