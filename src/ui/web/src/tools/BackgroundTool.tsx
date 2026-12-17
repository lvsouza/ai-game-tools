import { useTool } from "../state/store";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function BackgroundTool() {
  const tool = useTool("model3d.background");
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.image} preview label="Imagem" />
      <CanvasSourceButton toolId={tool.id} field={fields.image} types={["image"]} />
      <p className="hint">
        Remove o fundo de qualquer imagem (JPG, PNG ou WebP) com BiRefNet/TRELLIS e gera um PNG RGBA.
      </p>
    </>
  );
}
