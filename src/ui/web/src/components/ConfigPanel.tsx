import { useWorkspace, useTool } from "../state/store";
import { GenerateBar } from "./GenerateBar";
import { AnimationActionBar } from "./AnimationActionBar";
import { ManualRigActionBar } from "./ManualRigActionBar";
import { iconFor } from "./ToolRail";
import { TOOL_COMPONENTS } from "../tools";
import { IconChevronLeft } from "./icons";

/**
 * Painel contextual esquerdo (~320px): título da ferramenta + configuração
 * específica com scroll próprio e botão de geração fixo no rodapé.
 */
export function ConfigPanel() {
  const { toolId, configOpen, toggleConfig } = useWorkspace();
  const tool = useTool(toolId);
  const Config = toolId ? TOOL_COMPONENTS[toolId] : null;

  if (!configOpen) {
    return (
      <button
        type="button"
        className="config-reopen"
        onClick={toggleConfig}
        title="Abrir painel de criação"
      >
        <IconChevronLeft size={14} style={{ transform: "rotate(180deg)" }} />
      </button>
    );
  }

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
              <p className="tagline">{tool.ui?.tagline || tool.description}</p>
            </div>
          </>
        )}
      </header>
      <div className="config-scroll">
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
