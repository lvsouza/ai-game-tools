import { useEffect } from "react";
import { useWorkspace, useTool } from "../state/store";
import { AdvancedSettings } from "../components/AdvancedSettings";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";
import { ardyStore } from "../ardy/ardyStore";
import { modelFps } from "../ardy/types";

export function ArdyTool() {
  const tool = useTool("animation.ardy");
  const { getValue, t } = useWorkspace();
  const model = tool ? String(getValue(tool.id, "model") || "soma") : "soma";

  useEffect(() => {
    if (!tool) return;
    const snapshot = ardyStore.getSnapshot();
    if (snapshot.animations.length === 0) {
      ardyStore.setFps(modelFps(model));
    }
  }, [tool, model]);

  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.target} preview label={t("Rigged model")} />
      <CanvasSourceButton toolId={tool.id} field={fields.target} types={["model"]} />
      <p className="hint">
        {t(
          "Load a rigged model, click \"Abrir editor\" and create animation tabs. Each tab can hold several prompts in sequence and is generated as one named animation inside the same editor job."
        )}
      </p>
      <p className="hint">
        {t("The equivalent CLI is: aigametools animation ardy.")}
      </p>
      <AdvancedSettings tool={tool} />
    </>
  );
}
