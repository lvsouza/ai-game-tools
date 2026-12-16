import { useMemo } from "react";
import { useWorkspace } from "../state/store";
import {
  IconMic,
  IconMusic,
  IconWave,
  IconImage,
  IconWand,
  IconCube,
  IconBone,
  IconAnimation,
  IconFile,
  IconPuzzle,
} from "./icons";
import type { ComponentType } from "react";
import type { ToolCategory } from "../types";

const ICONS: Record<string, ComponentType<{ size?: number }>> = {
  speak: IconMic,
  music: IconMusic,
  sfx: IconWave,
  image: IconImage,
  imageEdit: IconWand,
  model3d: IconCube,
  texture: IconWand,
  rig: IconBone,
  animation: IconAnimation,
};

export function iconFor(_toolId: string, iconName?: string): ComponentType<{ size?: number }> {
  return (iconName && ICONS[iconName]) || IconFile;
}

/** Short label for the vertical rail (falls back to the full label). */
const SHORT_NAMES: Record<string, string> = {
  "audio.speak": "Falar",
  "audio.music": "Música",
  "audio.effect": "Efeito",
  "image.create": "Criar",
  "image.edit": "Editar",
  "model3d.create": "3D",
  "model3d.shape": "Shape",
  "model3d.texture": "Textura",
  "rig.create": "Rig",
  "rig.manual": "Manual",
  "animation.create": "Animação",
};

/** Narrow vertical tool bar à esquerda, à la Tripo — só as ferramentas, sem grupos. */
export function ToolRail() {
  const { config, toolId, setToolId, jobs, toolReadiness, isToolReady, openSettings } =
    useWorkspace();

  const runningTools = useMemo(() => {
    const set = new Set<string>();
    for (const job of jobs) {
      if (job.status === "running" || job.status === "queued") set.add(job.tool);
    }
    return set;
  }, [jobs]);

  const someUnavailable = useMemo(() => {
    if (!config || !toolReadiness) return false;
    return Object.entries(config.tools || {}).some(
      ([id, tool]) => !tool.ui?.hidden && toolReadiness[id] === false
    );
  }, [config, toolReadiness]);

  return (
    <aside className="tool-rail">
      <nav className="rail-nav" aria-label="Ferramentas">
        {(config?.categories || []).flatMap((category: ToolCategory) =>
          category.tools.map((toolIdItem) => {
            const tool = config?.tools?.[toolIdItem];
            if (!tool || tool.ui?.hidden || !isToolReady(toolIdItem)) return null;
            const Icon = iconFor(toolIdItem, tool.ui?.icon);
            const active = toolId === toolIdItem;
            return (
              <button
                key={toolIdItem}
                type="button"
                className={`rail-tool${active ? " active" : ""}`}
                onClick={() => setToolId(toolIdItem)}
                title={tool.label}
              >
                <span className="rail-icon">
                  <Icon size={17} />
                  {runningTools.has(toolIdItem) && <span className="rail-running" title="Job ativo" />}
                </span>
                <span className="rail-label">{SHORT_NAMES[toolIdItem] || tool.label}</span>
              </button>
            );
          })
        )}
        {someUnavailable && (
          <button
            type="button"
            className="rail-tool rail-extension"
            onClick={() => openSettings("tools")}
            title="Adicionar ou gerenciar ferramentas"
            aria-label="Adicionar ou gerenciar ferramentas"
          >
            <span className="rail-icon">
              <IconPuzzle size={17} />
            </span>
            <span className="rail-label">Extensões</span>
          </button>
        )}
      </nav>
    </aside>
  );
}
