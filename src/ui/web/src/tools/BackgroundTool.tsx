import { useWorkspace, useTool } from "../state/store";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function BackgroundTool() {
  const tool = useTool("model3d.background");
  const { t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label={t("Image")} />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />
      <p className="hint">
        {t(
          "Removes the background from any image (JPG, PNG or WebP) with BiRefNet/TRELLIS and generates an RGBA PNG."
        )}
      </p>
    </>
  );
}
