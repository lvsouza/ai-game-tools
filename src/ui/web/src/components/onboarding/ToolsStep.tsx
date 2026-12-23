import { Check, CircleAlert, Download } from "lucide-react";
import { formatSize } from "../../api/client";
import { useWorkspace } from "../../state/store";
import type { ToolConfig, WorkspaceType } from "../../types";
import type { RequirementSource } from "../../utils/dependencies";
import {
  sourceInstalled,
  sourceMissingSize,
} from "../../utils/dependencies";
import { ToolCard } from "./ToolCard";
import { evaluateToolHardware, type MachineProfile } from "./hardware";

interface ToolsStepProps {
  types: WorkspaceType[];
  toolsById: Record<string, ToolConfig>;
  sourcesById: Map<string, RequirementSource>;
  sharedUsage: Map<string, number>;
  profile: MachineProfile;
}

/** Third slide: every tool grouped by workspace type, with inline downloads. */
export function ToolsStep({
  types,
  toolsById,
  sourcesById,
  sharedUsage,
  profile,
}: ToolsStepProps) {
  const { dependencies, t } = useWorkspace();
  const sources = Array.from(sourcesById.values());
  const installedCount = sources.filter(sourceInstalled).length;
  const missingSize = sources.reduce((total, source) => total + sourceMissingSize(source), 0);
  const activeCount = [...(dependencies?.operations || []), ...(dependencies?.queue || [])]
    .filter((op) => op.kind === "install").length;
  const diskFree = profile.diskFree ?? null;
  const lowDisk = diskFree != null && missingSize > diskFree;

  const sections = types
    .map((type) => ({
      type,
      tools: type.tools.filter((id) => toolsById[id] && !toolsById[id].ui?.hidden),
    }))
    .filter((section) => section.tools.length > 0);

  return (
    <div className="onboarding-slide tools-step">
      <h1 className="onboarding-title">{t("Choose your tools")}</h1>
      <p className="onboarding-lead">
        {t(
          "Install only what you need. Downloads run in parallel and continue in the background."
        )}
      </p>

      <div className="ot-summary">
        <span className="ot-summary-item ok">
          <Check size={13} /> {t("{count} installed", { count: installedCount })}
        </span>
        {activeCount > 0 && (
          <span className="ot-summary-item">
            <Download size={13} /> {t("{count} downloading", { count: activeCount })}
          </span>
        )}
        {missingSize > 0 && (
          <span className="ot-summary-item">
            {t("{size} to download", { size: formatSize(missingSize) })}
          </span>
        )}
        {diskFree != null && (
          <span className={`ot-summary-item${lowDisk ? " warn" : ""}`}>
            {t("{size} free on disk", { size: formatSize(diskFree) })}
          </span>
        )}
      </div>

      {lowDisk && (
        <p className="hw-note warn">
          <CircleAlert size={14} />
          {t("Not enough disk space for everything you selected.")}
        </p>
      )}

      <div className="ot-sections">
        {sections.map(({ type, tools }) => (
          <section className="ot-section" key={type.id}>
            <div className="ot-section-head">
              <h3>{type.label}</h3>
              <span className="muted">{tools.length}</span>
            </div>
            <div className="ot-grid">
              {tools.map((id) => {
                const source = sourcesById.get(id);
                const shared = Boolean(
                  source?.dependencies.some((dep) => (sharedUsage.get(dep.id) || 0) > 1)
                );
                return (
                  <ToolCard
                    key={id}
                    tool={toolsById[id]}
                    source={source}
                    hardware={evaluateToolHardware(source, profile)}
                    shared={shared}
                  />
                );
              })}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
