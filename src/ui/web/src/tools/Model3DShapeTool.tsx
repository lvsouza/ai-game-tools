import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function Model3DShapeTool() {
  const tool = useTool("model3d.shape");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const mode = String(getValue(tool.id, "mode") || "staged");
  const usesTexture = mode !== "shape";

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label={t("Input image")} />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />

      <FieldRenderer
        field={fields.mode}
        value={getValue(tool.id, "mode")}
        onChange={(value) => setValue(tool.id, "mode", value)}
      />

      <p className="hint">
        {mode === "shape"
          ? t("Generates only the mesh and preserves state.pt to texture later in the Texture 3D tab.")
          : mode === "staged"
            ? t("Generates the shape then the texture using the saved state. The steps are preserved.")
            : t("Runs the integrated pipeline in one pass. Does not preserve shape/state for retexturing.")}
      </p>

      <FormSection title="Shape">
        {fields.work_profile && (
          <FieldRenderer
            field={fields.work_profile}
            value={getValue(tool.id, "work_profile")}
            onChange={(value) => setValue(tool.id, "work_profile", value)}
          />
        )}
        <FieldRenderer
          field={fields.pipeline}
          value={getValue(tool.id, "pipeline")}
          onChange={(value) => setValue(tool.id, "pipeline", value)}
        />
        <FieldRenderer
          field={fields.seed}
          toolId={tool.id}
          value={getValue(tool.id, "seed")}
          onChange={(value) => setValue(tool.id, "seed", value)}
        />
        <FieldRenderer
          field={fields.steps}
          value={getValue(tool.id, "steps")}
          onChange={(value) => setValue(tool.id, "steps", value)}
        />
      </FormSection>

      {usesTexture && (
        <FormSection title={mode === "integrated" ? t("Integrated texture") : t("Texture")}>
          <FieldRenderer
            field={fields.texture_size}
            value={getValue(tool.id, "texture_size")}
            onChange={(value) => setValue(tool.id, "texture_size", value)}
          />
          {mode === "integrated" ? (
            <FieldRenderer
              field={fields.decimation}
              value={getValue(tool.id, "decimation")}
              onChange={(value) => setValue(tool.id, "decimation", value)}
            />
          ) : (
            <FieldRenderer
              field={fields.faces}
              value={getValue(tool.id, "faces")}
              onChange={(value) => setValue(tool.id, "faces", value)}
            />
          )}
        </FormSection>
      )}

      {usesTexture && <AdvancedSettings tool={tool} />}
    </>
  );
}
