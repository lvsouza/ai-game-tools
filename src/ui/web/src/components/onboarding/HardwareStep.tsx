import {
  CircuitBoard,
  CircleAlert,
  Cpu,
  HardDrive,
  MemoryStick,
} from "lucide-react";
import type { ReactNode } from "react";
import { formatSize } from "../../api/client";
import { useWorkspace } from "../../state/store";
import type { SystemMetrics, ToolConfig, WorkspaceType } from "../../types";
import type { RequirementSource } from "../../utils/dependencies";
import {
  bytesToGb,
  evaluateToolHardware,
  type MachineProfile,
} from "./hardware";

interface HardwareStepProps {
  profile: MachineProfile;
  metrics: SystemMetrics | null;
  loading: boolean;
  error: string | null;
  types: WorkspaceType[];
  toolsById: Record<string, ToolConfig>;
  sourcesById: Map<string, RequirementSource>;
}

function vendorLabel(vendor: string): string {
  if (vendor === "amd") return "AMD (ROCm)";
  if (vendor === "nvidia") return "NVIDIA (CUDA)";
  return "";
}

/** Second slide: machine summary and per-category compatibility. */
export function HardwareStep({
  profile,
  metrics,
  loading,
  error,
  types,
  toolsById,
  sourcesById,
}: HardwareStepProps) {
  const { t } = useWorkspace();
  const vramGb = bytesToGb(profile.vramTotal);
  const gpuDetail = profile.gpuAvailable
    ? [vendorLabel(profile.vendor), profile.arch, vramGb ? `${vramGb.toFixed(0)} GB` : null]
        .filter(Boolean)
        .join(" · ")
    : undefined;

  const groups = types
    .map((type) => {
      const ids = type.tools.filter((id) => toolsById[id] && !toolsById[id].ui?.hidden);
      const verdicts = ids.map((id) => evaluateToolHardware(sourcesById.get(id), profile));
      return {
        type,
        total: ids.length,
        unavailable: verdicts.filter((item) => item.level === "unavailable").length,
        limited: verdicts.filter((item) => item.level === "limited").length,
      };
    })
    .filter((group) => group.total > 0);

  const vramShort =
    profile.vramTotal != null &&
    groups.length > 0 &&
    groups.some((group) =>
      group.type.tools
        .filter((id) => toolsById[id] && !toolsById[id].ui?.hidden)
        .some((id) => evaluateToolHardware(sourcesById.get(id), profile).vramShort)
    );
  const vendorMismatch =
    profile.gpuAvailable &&
    profile.vendor === "nvidia" &&
    groups.some((group) =>
      group.type.tools
        .filter((id) => toolsById[id] && !toolsById[id].ui?.hidden)
        .some((id) => evaluateToolHardware(sourcesById.get(id), profile).vendorMismatch)
    );
  const lowDisk = profile.diskFree != null && profile.diskFree < 20 * 1024 ** 3;

  return (
    <div className="onboarding-slide hardware-step">
      <h1 className="onboarding-title">{t("Your hardware")}</h1>
      <p className="onboarding-lead">
        {t(
          "We checked this machine so you know which tools run here before downloading anything."
        )}
      </p>

      {loading && (
        <div className="hw-loading">
          <span className="spinner" /> {t("Checking your machine…")}
        </div>
      )}

      {!loading && error && (
        <div className="error-banner">
          <CircleAlert size={15} /> {error}
        </div>
      )}

      <div className="hw-machine">
        <MachineRow
          icon={<Cpu size={16} />}
          label="CPU"
          value={metrics?.cpu?.name || t("Unknown processor")}
          detail={
            metrics?.cpu?.cores
              ? t("{count} cores", { count: metrics.cpu.cores })
              : undefined
          }
        />
        <MachineRow
          icon={<MemoryStick size={16} />}
          label="RAM"
          value={metrics?.ram ? formatSize(metrics.ram.total) : t("Unavailable")}
        />
        <MachineRow
          icon={<CircuitBoard size={16} />}
          label="GPU"
          value={
            profile.gpuAvailable
              ? profile.gpuName || vendorLabel(profile.vendor) || t("Graphics card")
              : t("No GPU detected")
          }
          detail={gpuDetail}
          tone={profile.gpuAvailable ? "ok" : "warn"}
        />
        <MachineRow
          icon={<HardDrive size={16} />}
          label="Disk"
          value={
            profile.diskFree != null
              ? t("{free} free of {total}", {
                  free: formatSize(profile.diskFree),
                  total: formatSize(profile.diskTotal || 0),
                })
              : t("Unavailable")
          }
          tone={lowDisk ? "warn" : undefined}
        />
      </div>

      <div className="hw-compat">
        <div className="hw-compat-head">
          <b>{t("Compatibility")}</b>
          <span className="hint">
            {t(
              "GPU tools use ROCm, CUDA or Vulkan. CPU tools run anywhere; 8 GB cards use the low-VRAM profiles."
            )}
          </span>
        </div>
        <div className="hw-compat-grid">
          {groups.map(({ type, total, unavailable, limited }) => {
            const usable = total - unavailable;
            return (
              <div key={type.id} className="hw-compat-item">
                <div className="hw-compat-top">
                  <span className="hw-compat-name">{type.label}</span>
                  <span className={`hw-compat-count${unavailable ? " warn" : ""}`}>
                    {usable}/{total}
                  </span>
                </div>
                <div className="hw-compat-bar" aria-hidden="true">
                  <span
                    className="hw-compat-ok"
                    style={{ width: `${total ? ((usable - limited) / total) * 100 : 0}%` }}
                  />
                  <span
                    className="hw-compat-warn"
                    style={{ width: `${total ? (limited / total) * 100 : 0}%` }}
                  />
                </div>
                {unavailable > 0 && (
                  <span className="hw-compat-note">
                    {t("{count} need a GPU", { count: unavailable })}
                  </span>
                )}
                {unavailable === 0 && limited > 0 && (
                  <span className="hw-compat-note warn">
                    {t("{count} may be limited", { count: limited })}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className="hw-notes">
        {!profile.gpuAvailable && (
          <p className="hw-note warn">
            <CircleAlert size={14} />
            {t("No GPU detected: GPU tools will be unavailable, but CPU tools still work.")}
          </p>
        )}
        {vramShort && (
          <p className="hw-note warn">
            <CircleAlert size={14} />
            {t(
              "Your GPU may be too small for some tools; they can still run with the low-VRAM profile."
            )}
          </p>
        )}
        {vendorMismatch && (
          <p className="hw-note">
            <CircleAlert size={14} />
            {t("NVIDIA support is best effort for some tools.")}
          </p>
        )}
        {lowDisk && (
          <p className="hw-note warn">
            <CircleAlert size={14} />
            {t("Little disk space left: large downloads may not fit.")}
          </p>
        )}
        {profile.gpuAvailable && !vramShort && !vendorMismatch && (
          <p className="hw-note ok">
            {t("Your GPU is ready for the GPU tools.")}
          </p>
        )}
      </div>
    </div>
  );
}

function MachineRow({
  icon,
  label,
  value,
  detail,
  tone,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  detail?: string;
  tone?: "ok" | "warn";
}) {
  return (
    <div className="hw-row-item">
      <span className="hw-row-icon">{icon}</span>
      <div className="hw-row-text">
        <span className="hw-row-label">{label}</span>
        <span className="hw-row-value" title={value}>
          {value}
        </span>
        {detail && <span className="hw-row-detail">{detail}</span>}
      </div>
      {tone && <span className={`hw-row-tone ${tone}`} aria-hidden="true" />}
    </div>
  );
}
