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
  IconChevronLeft,
  IconChevronRight,
  IconFile,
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
  rig: IconBone,
};

const CATEGORY_COLORS: Record<string, string> = {
  audio: "var(--cat-audio)",
  image: "var(--cat-image)",
  model3d: "var(--cat-model3d)",
  rig: "var(--cat-rig)",
};

export function iconFor(_toolId: string, iconName?: string): ComponentType<{ size?: number }> {
  return (iconName && ICONS[iconName]) || IconFile;
}

/** Left navigation grouped by category, collapsible to icons. */
export function Sidebar({
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  onCloseMobile,
}: {
  collapsed: boolean;
  onToggleCollapsed: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  const { config, toolId, setToolId, jobs } = useWorkspace();

  const runningTools = useMemo(() => {
    const set = new Set<string>();
    for (const job of jobs) {
      if (job.status === "running" || job.status === "queued") set.add(job.tool);
    }
    return set;
  }, [jobs]);

  return (
    <aside className={`sidebar${mobileOpen ? " mobile-open" : ""}`}>
      <nav className="sidebar-nav" aria-label="Ferramentas">
        {(config?.categories || []).map((category: ToolCategory) => (
          <div key={category.id}>
            <div
              className="nav-category"
              style={{ ["--cat-color" as string]: CATEGORY_COLORS[category.id] || "var(--text-3)" }}
            >
              <span>{category.label}</span>
            </div>
            {category.tools.map((toolIdItem) => {
              const tool = config?.tools?.[toolIdItem];
              if (!tool) return null;
              const Icon = iconFor(toolIdItem, tool.ui?.icon);
              const active = toolId === toolIdItem;
              return (
                <button
                  key={toolIdItem}
                  type="button"
                  className={`nav-tool${active ? " active" : ""}`}
                  onClick={() => {
                    setToolId(toolIdItem);
                    onCloseMobile();
                  }}
                  title={tool.label}
                >
                  <Icon size={17} />
                  <span>{tool.label}</span>
                  {runningTools.has(toolIdItem) && <span className="nav-running" title="Job ativo" />}
                </button>
              );
            })}
          </div>
        ))}
      </nav>
      <div className="sidebar-footer">
        <button
          type="button"
          className="btn subtle small"
          onClick={onToggleCollapsed}
          title={collapsed ? "Expandir" : "Recolher"}
        >
          {collapsed ? <IconChevronRight size={15} /> : <IconChevronLeft size={15} />}
          {!collapsed && "Recolher"}
        </button>
      </div>
    </aside>
  );
}
