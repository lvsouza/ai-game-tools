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
  const { getValue, setValue, jobs, selectedJobId, formRestoring, t } = useWorkspace();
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
      <FormField label={t("Texture source")} htmlFor={false}>
        <SegmentedControl
          options={[
            { value: "shape", label: t("Project shape") },
            { value: "mesh", label: t("External mesh") },
          ]}
          value={mode}
          disabled={locked}
          ariaLabel={t("Texture source")}
          onChange={(value) => {
            if (!locked) setValue(tool.id, "texture_mode", value);
          }}
        />
      </FormField>

      {mode === "shape" ? (
        <>
          <JobPicker
            label={t("Source shape")}
            jobs={shapeJobs}
            value={String(getValue(tool.id, "source_job") || "")}
            selectedJobId={selectedJobId}
            disabled={locked}
            onChange={(id) => setValue(tool.id, "source_job", id)}
          />
          <p className="hint">
            {t(
              "Reuses the mesh and state.pt from the shape to generate new texture variations without redoing the geometry."
            )}
          </p>
        </>
      ) : (
        <>
          <UploadArea toolId={tool.id} field={fields.mesh} label={t("Mesh to texture")} preview />
          <p className="hint">
            {t("Accepts .glb/.gltf/.obj. To keep the rig, texture before rigging.")}
          </p>
          <JobPicker
            label={t("Project reference (optional)")}
            jobs={referenceJobs}
            value={String(getValue(tool.id, "reference_job") || "")}
            selectedJobId={selectedJobId}
            disabled={locked}
            onChange={(id) => setValue(tool.id, "reference_job", id)}
          />
          <UploadArea
            toolId={tool.id}
            field={fields.reference_image}
            label={t("Reference image (optional)")}
            preview
          />
          <p className="hint">
            {t(
              "A reference is required: use the selected job's background or upload an image."
            )}
          </p>
        </>
      )}

      <FormSection title={t("Texture")}>
        {fields.work_profile && (
          <FieldRenderer
            field={fields.work_profile}
            value={getValue(tool.id, "work_profile")}
            onChange={(value) => setValue(tool.id, "work_profile", value)}
          />
        )}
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
  const { t } = useWorkspace();
  const selected = jobs.find((job) => job.id === selectedJobId);
  return (
    <FormField id={id} label={label} hint={jobs.length === 0 ? t("No completed shape yet.") : undefined}>
      <select id={id} value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
        <option value="">{t("select…")}</option>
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
              {t("Use canvas job")}
            </button>
          )}
          {value && (
            <button
              type="button"
              className="btn subtle small"
              disabled={disabled}
              onClick={() => onChange("")}
            >
              {t("Clear source")}
            </button>
          )}
        </FormActions>
      )}
    </FormField>
  );
}
