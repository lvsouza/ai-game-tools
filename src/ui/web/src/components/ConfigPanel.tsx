import { useWorkspace, useTool } from "../state/store";
import { GenerateBar } from "./GenerateBar";
import { AnimationActionBar } from "./AnimationActionBar";
import { ManualRigActionBar } from "./ManualRigActionBar";
import { ArdyFooterBar } from "./ardy/ArdyFooterBar";
import { AudioEditorFooterBar } from "./audio/AudioEditorFooterBar";
import { iconFor } from "./ToolRail";
import { TOOL_COMPONENTS } from "../tools";
import { ExternalLink } from "lucide-react";

/**
 * Left contextual panel (~320px): tool title + specific configuration with
 * its own scroll and a fixed generate button in the footer.
 */
export function ConfigPanel() {
  const { toolId, configOpen, t } = useWorkspace();
  const tool = useTool(toolId);
  const Config = toolId ? TOOL_COMPONENTS[toolId] : null;

  if (!configOpen) return null;

  return (
    <aside className="config-panel">
      <header className="config-head">
        {tool && (
          <>
            <span className="config-icon">
              {(() => {
                const Icon = iconFor(tool.id, tool.ui?.icon);
                return <Icon size={19} />;
              })()}
            </span>
            <div className="config-titles">
              <h1>{tool.label}</h1>
              <p className="tagline" title={tool.ui?.tagline || tool.description}>
                {tool.ui?.tagline || tool.description}
              </p>
              {tool.ui?.experimental && (
                <span
                  className="config-badge"
                  title={t("Experimental: review the result before using it in production.")}
                >
                  {t("Experimental")}
                </span>
              )}
              {tool.ui?.source && (
                <a
                  className="config-source"
                  href={tool.ui.source.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={t("Open {label}", { label: tool.ui.source.label })}
                >
                  <ExternalLink size={11} />
                  <span>{tool.ui.source.label}</span>
                </a>
              )}
            </div>
          </>
        )}
      </header>
      <div className="config-scroll" key={toolId || "none"}>
        {Config ? (
          <Config key={toolId || "none"} />
        ) : (
          <p className="config-empty-hint">
            {t("No tools ready at the moment. Use the")} <b>{t("Extensions")}</b>{" "}
            {t("button in the sidebar to open Settings and install what you need.")}
          </p>
        )}
      </div>
      <footer className="config-foot">
        {tool &&
          (tool.id === "animation.ardy" ? (
            <ArdyFooterBar />
          ) : tool.id === "audio.editor" ? (
            <AudioEditorFooterBar />
          ) : tool.ui?.client ? (
            tool.id === "rig.manual" ? <ManualRigActionBar /> : <AnimationActionBar />
          ) : (
            <GenerateBar toolId={tool.id} />
          ))}
      </footer>
    </aside>
  );
}
