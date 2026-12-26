import { useWorkspace, useTool } from "../state/store";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";

export function AudioEditorTool() {
  const tool = useTool("audio.editor");
  const { t } = useWorkspace();
  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.audio} label={t("Audio")} />
      <CanvasSourceButton toolId={tool.id} field={fields.audio} types={["audio"]} />
    </>
  );
}
