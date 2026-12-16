import { useId } from "react";
import { useWorkspace, useTool } from "../state/store";
import { FormActions, FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { FormField, SegmentedControl } from "../components/FormControls";
import { jobTitle } from "./shared";
import type { JobSummary } from "../types";

export function Model3DTextureTool() {
  const tool = useTool("model3d.texture");
  const { getValue, setValue, jobs, selectedJobId, formRestoring } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const mode = String(getValue(tool.id, "texture_mode") || "shape");
  const locked = formRestoring;

  const reusableShape = (job: JobSummary) =>
    job.tool === "model3d.shape" &&
    String(job.values?.mode || "staged") !== "integrated";
  const shapeJobs = jobs.filter((job) => job.status === "done" && reusableShape(job));
  const referenceJobs = jobs.filter(
    (job) =>
      job.status === "done" &&
      (reusableShape(job) || job.tool === "model3d.texture")
  );

  return (
    <>
      <FormField label="Origem da textura" htmlFor={false}>
        <SegmentedControl
          options={[
            { value: "shape", label: "Shape do projeto" },
            { value: "mesh", label: "Malha externa" },
          ]}
          value={mode}
          disabled={locked}
          ariaLabel="Origem da textura"
          onChange={(value) => {
            if (!locked) setValue(tool.id, "texture_mode", value);
          }}
        />
      </FormField>

      {mode === "shape" ? (
        <>
          <JobPicker
            label="Shape de origem"
            jobs={shapeJobs}
            value={String(getValue(tool.id, "source_job") || "")}
            selectedJobId={selectedJobId}
            disabled={locked}
            onChange={(id) => setValue(tool.id, "source_job", id)}
          />
          <p className="hint">
            Reutiliza o mesh e o state.pt do shape para gerar novas variações de textura sem
            refazer a geometria.
          </p>
        </>
      ) : (
        <>
          <UploadArea toolId={tool.id} field={fields.mesh} label="Malha para texturizar" preview />
          <p className="hint">
            Aceita .glb/.gltf/.obj. Para manter o rig, texturize antes de rigar.
          </p>
          <JobPicker
            label="Referência do projeto (opcional)"
            jobs={referenceJobs}
            value={String(getValue(tool.id, "reference_job") || "")}
            selectedJobId={selectedJobId}
            disabled={locked}
            onChange={(id) => setValue(tool.id, "reference_job", id)}
          />
          <UploadArea
            toolId={tool.id}
            field={fields.reference_image}
            label="Imagem de referência (opcional)"
            preview
          />
          <p className="hint">
            É necessária uma referência: use o background do job selecionado ou envie uma imagem.
          </p>
        </>
      )}

      <FormSection title="Textura">
        <FieldRenderer
          field={fields.seed}
          toolId={tool.id}
          value={getValue(tool.id, "seed")}
          onChange={(value) => setValue(tool.id, "seed", value)}
        />
        <FieldRenderer
          field={fields.texture_size}
          value={getValue(tool.id, "texture_size")}
          onChange={(value) => setValue(tool.id, "texture_size", value)}
        />
        <FieldRenderer
          field={fields.faces}
          value={getValue(tool.id, "faces")}
          onChange={(value) => setValue(tool.id, "faces", value)}
        />
        <FieldRenderer
          field={fields.steps}
          value={getValue(tool.id, "steps")}
          onChange={(value) => setValue(tool.id, "steps", value)}
        />
      </FormSection>

      <AdvancedSettings tool={tool} />
    </>
  );
}

interface JobPickerProps {
  label: string;
  jobs: JobSummary[];
  value: string;
  selectedJobId: string | null;
  onChange: (id: string) => void;
  disabled?: boolean;
}

function JobPicker({ label, jobs, value, selectedJobId, onChange, disabled }: JobPickerProps) {
  const id = useId();
  const selected = jobs.find((job) => job.id === selectedJobId);
  return (
    <FormField id={id} label={label} hint={jobs.length === 0 ? "Nenhum shape concluído ainda." : undefined}>
      <select id={id} value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
        <option value="">selecione…</option>
        {jobs.map((job) => (
          <option key={job.id} value={job.id}>
            {jobTitle(job)} · {job.created || job.id}
          </option>
        ))}
      </select>
      {(selected || value) && (
        <FormActions>
          {selected && (
            <button
              type="button"
              className="btn subtle small"
              disabled={disabled}
              onClick={() => onChange(selected.id)}
            >
              Usar job do canvas
            </button>
          )}
          {value && (
            <button
              type="button"
              className="btn subtle small"
              disabled={disabled}
              onClick={() => onChange("")}
            >
              Limpar origem
            </button>
          )}
        </FormActions>
      )}
    </FormField>
  );
}
