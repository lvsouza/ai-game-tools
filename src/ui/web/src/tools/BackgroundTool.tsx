import { useWorkspace, useTool } from "../state/store";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";
import { FieldRenderer } from "../components/FieldRenderer";

export function BackgroundTool() {
  const tool = useTool("model3d.background");
  const { getValue, setValue, t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label={t("Image")} />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />
      {fields.dtype && (
        <FieldRenderer
          field={fields.dtype}
          value={getValue(tool.id, "dtype")}
          onChange={(value) => setValue(tool.id, "dtype", value)}
        />
      )}
      <p className="hint">
        {t(
          "Removes the background from any image (JPG, PNG or WebP) with BiRefNet and generates an RGBA PNG. FP32 uses more VRAM but improves difficult edges."
        )}
      </p>
    </>
  );
}
