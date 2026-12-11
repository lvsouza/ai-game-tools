import type { ReactNode } from "react";
import { useTool } from "../state/store";
import { categoryAccent } from "../tools/shared";
import { ResultPanel } from "./ResultPanel";
import { iconFor } from "./Sidebar";
import type { ToolConfig } from "../types";
import type { Artifact, JobSnapshot } from "../types";

interface ToolShellProps {
  toolId: string;
  /** Left column smaller (e.g. image edit: result is the protagonist). */
  narrowLeft?: boolean;
  children: ReactNode;
  renderArtifacts?: (artifacts: Artifact[], job: JobSnapshot) => ReactNode;
}

/** Common tool screen chrome: header + creation/result grid. */
export function ToolShell({ toolId, narrowLeft, children, renderArtifacts }: ToolShellProps) {
  const tool: ToolConfig | null = useTool(toolId);
  if (!tool) return null;
  const Icon = iconFor(tool.id, tool.ui?.icon);
  const accent = categoryAccent(tool.category);

  return (
    <div style={{ ["--tool-accent" as string]: accent }}>
      <header className="tool-head">
        <span className="tool-head-icon">
          <Icon size={22} />
        </span>
        <div>
          <h1>{tool.label}</h1>
          <p className="tagline">{tool.ui?.tagline || tool.description}</p>
        </div>
        <span className="pill">{tool.category}</span>
      </header>
      <div className={`tool-grid${narrowLeft ? " narrow-left" : ""}`}>
        <div className="creation-col fade-up">{children}</div>
        <div className="result-col">
          <ResultPanel tool={tool} renderArtifacts={renderArtifacts} />
        </div>
      </div>
    </div>
  );
}

interface SettingsCardProps {
  title?: string;
  children: ReactNode;
  cols?: 1 | 2;
}

/** Card grouping primary configuration controls. */
export function SettingsCard({ title, children, cols }: SettingsCardProps) {
  return (
    <section className="settings-card">
      {title && <span className="section-title">{title}</span>}
      {cols === 2 ? <div className="field-row">{children}</div> : children}
    </section>
  );
}
