import { useMemo } from "react";
import type { CSSProperties, ComponentType } from "react";
import { useWorkspace } from "../state/store";
import {
  IconMic,
  IconMusic,
  IconWave,
  IconImage,
  IconWand,
  IconCube,
  IconCutout,
  IconFast3D,
  IconShape,
  IconTexture,
  IconMesh,
  IconLod,
  IconRigAuto,
  IconRigManual,
  IconAnimation,
  IconRetarget,
  IconFile,
  IconPuzzle,
} from "./icons";

const ICONS: Record<string, ComponentType<{ size?: number }>> = {
  speak: IconMic,
  music: IconMusic,
  sfx: IconWave,
  image: IconImage,
  imageEdit: IconWand,
  cutout: IconCutout,
  fast3d: IconFast3D,
  shape: IconShape,
  texture: IconTexture,
  model3d: IconCube,
  mesh: IconMesh,
  lod: IconLod,
  rigAuto: IconRigAuto,
  rigManual: IconRigManual,
  animation: IconAnimation,
  retarget: IconRetarget,
};

export function iconFor(_toolId: string, iconName?: string): ComponentType<{ size?: number }> {
  return (iconName && ICONS[iconName]) || IconFile;
}

/** Vertical rail listing every ready tool of the selected workspace type. */
export function ToolRail() {
  const {
    config,
    toolId,
    setToolId,
    activeType,
    jobs,
    toolReadiness,
    isToolReady,
    openSettings,
  } = useWorkspace();

  const tools = useMemo(() => {
    const types = config?.types || [];
    if (!config || !types.length) return [];
    const selected = types.find((type) => type.id === activeType) || types[0];
    return (selected?.tools || [])
      .map((id) => config.tools?.[id])
      .filter((tool): tool is NonNullable<typeof tool> => {
        return !!tool && !tool.ui?.hidden && isToolReady(tool.id);
      });
  }, [config, activeType, isToolReady]);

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
      <div className="rail-scroll">
        <nav
          key={activeType || "none"}
          className="rail-nav rail-tools"
          aria-label="Ferramentas"
        >
          {tools.map((tool, index) => {
            const Icon = iconFor(tool.id, tool.ui?.icon);
            const active = toolId === tool.id;
            return (
              <button
                key={tool.id}
                type="button"
                className={`rail-tool rail-tool-item${active ? " active" : ""}`}
                style={{ "--i": index } as CSSProperties}
                onClick={() => setToolId(tool.id)}
                title={tool.label}
                aria-current={active ? "true" : undefined}
              >
                <span className="rail-icon">
                  <Icon size={17} />
                  {runningTools.has(tool.id) && (
                    <span className="rail-running" title="Job ativo" />
                  )}
                </span>
                <span className="rail-label">{tool.label}</span>
              </button>
            );
          })}
          {tools.length === 0 && (
            <p className="rail-empty">Nenhuma ferramenta pronta neste tipo.</p>
          )}
        </nav>
      </div>
      {someUnavailable && (
        <div className="rail-footer">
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
        </div>
      )}
    </aside>
  );
}
