import { useWorkspace, useTool } from "../state/store";
import { GenerateBar } from "./GenerateBar";
import { AnimationActionBar } from "./AnimationActionBar";
import { ManualRigActionBar } from "./ManualRigActionBar";
import { iconFor } from "./ToolRail";
import { TOOL_COMPONENTS } from "../tools";
import { IconExternal } from "./icons";

/**
 * Painel contextual esquerdo (~320px): título da ferramenta + configuração
 * específica com scroll próprio e botão de geração fixo no rodapé.
 */
export function ConfigPanel() {
  const { toolId, configOpen } = useWorkspace();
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
              {tool.ui?.source && (
                <a
                  className="config-source"
                  href={tool.ui.source.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={`Abrir ${tool.ui.source.label}`}
                >
                  <IconExternal size={11} />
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
            Nenhuma ferramenta pronta no momento. Use o botão <b>Extensões</b> na barra
            lateral para abrir Configurações → Ferramentas e instalar o que precisar.
          </p>
        )}
      </div>
      <footer className="config-foot">
        {tool &&
          (tool.ui?.client ? (
            tool.id === "rig.manual" ? <ManualRigActionBar /> : <AnimationActionBar />
          ) : (
            <GenerateBar toolId={tool.id} />
          ))}
      </footer>
    </aside>
  );
}
