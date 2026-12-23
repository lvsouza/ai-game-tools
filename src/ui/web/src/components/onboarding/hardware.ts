import type {
  DependencyHardware,
  DependencyTool,
  HealthInfo,
  SystemMetrics,
} from "../../types";
import type { RequirementSource } from "../../utils/dependencies";

export type HardwareLevel =
  | "ready"
  | "limited"
  | "unavailable"
  | "cpu"
  | "browser";

export interface MachineProfile {
  vendor: string;
  arch?: string;
  gpuAvailable: boolean;
  gpuName?: string;
  vramTotal?: number | null;
  ramTotal?: number | null;
  cpuName?: string;
  cpuCores?: number;
  diskFree?: number | null;
  diskTotal?: number | null;
}

const GB = 1024 ** 3;

export function buildMachineProfile(
  health: HealthInfo | null,
  metrics: SystemMetrics | null
): MachineProfile {
  const vendor = health?.device?.vendor || metrics?.gpu?.vendor || "none";
  return {
    vendor,
    arch: health?.device?.arch || health?.device?.gpu_arch,
    gpuAvailable: Boolean(health?.device?.gpu ?? metrics?.gpu?.available),
    gpuName: metrics?.gpu?.name,
    vramTotal: metrics?.gpu?.vram_total ?? null,
    ramTotal: metrics?.ram?.total ?? null,
    cpuName: metrics?.cpu?.name,
    cpuCores: metrics?.cpu?.cores,
    diskFree: health?.disk?.free ?? null,
    diskTotal: health?.disk?.total ?? null,
  };
}

export function bytesToGb(value: number | null | undefined): number | undefined {
  return value ? value / GB : undefined;
}

export interface ToolHardwareInfo {
  hardware: DependencyHardware | null;
  hasDependency: boolean;
  level: HardwareLevel;
  backend: string | null;
  vramGb?: number;
  ramGb?: number;
  vramShort: boolean;
  ramShort: boolean;
  vendorMismatch: boolean;
}

const COMPUTE_RANK: Record<string, number> = { none: 0, cpu: 1, any: 2, gpu: 3 };

/** Strictest requirement across a tool's direct + transitive dependencies. */
export function mergeHardware(deps: DependencyTool[]): DependencyHardware | null {
  const merged: DependencyHardware = {};
  let found = false;
  for (const dep of deps) {
    const hardware = dep.hardware;
    if (!hardware) continue;
    found = true;
    if (
      hardware.compute &&
      COMPUTE_RANK[hardware.compute] > COMPUTE_RANK[merged.compute || "none"]
    ) {
      merged.compute = hardware.compute;
    }
    if (hardware.backends?.length) {
      merged.backends = Array.from(
        new Set([...(merged.backends || []), ...hardware.backends])
      );
    }
    if (hardware.min_vram_gb) {
      merged.min_vram_gb = Math.max(merged.min_vram_gb || 0, hardware.min_vram_gb);
    }
    if (hardware.min_ram_gb) {
      merged.min_ram_gb = Math.max(merged.min_ram_gb || 0, hardware.min_ram_gb);
    }
    if (hardware.note) merged.note = hardware.note;
  }
  return found ? merged : null;
}

function backendFor(
  backends: string[],
  profile: MachineProfile
): { backend: string | null; mismatch: boolean } {
  if (!profile.gpuAvailable || backends.length === 0) {
    return { backend: null, mismatch: false };
  }
  if (backends.includes("vulkan")) return { backend: "vulkan", mismatch: false };
  if (profile.vendor === "amd" && backends.includes("rocm")) {
    return { backend: "rocm", mismatch: false };
  }
  if (profile.vendor === "nvidia" && backends.includes("cuda")) {
    return { backend: "cuda", mismatch: false };
  }
  return { backend: backends[0], mismatch: true };
}

export function evaluateToolHardware(
  source: RequirementSource | undefined,
  profile: MachineProfile
): ToolHardwareInfo {
  const hardware = source ? mergeHardware(source.dependencies) : null;
  const compute = hardware?.compute || "none";
  const vramGb = hardware?.min_vram_gb;
  const ramGb = hardware?.min_ram_gb;
  const vramTotalGb = bytesToGb(profile.vramTotal);
  const ramTotalGb = bytesToGb(profile.ramTotal);
  const vramShort = Boolean(
    vramGb && vramTotalGb != null && vramTotalGb + 0.5 < vramGb
  );
  const ramShort = Boolean(ramGb && ramTotalGb != null && ramTotalGb + 0.5 < ramGb);
  const { backend, mismatch } = backendFor(hardware?.backends || [], profile);

  let level: HardwareLevel;
  if (!source) {
    level = "browser";
  } else if (compute === "gpu") {
    if (!profile.gpuAvailable) level = "unavailable";
    else if (!backend || mismatch || vramShort || ramShort) level = "limited";
    else level = "ready";
  } else if (compute === "cpu") {
    level = ramShort ? "limited" : "cpu";
  } else if (compute === "any") {
    level = ramShort ? "limited" : backend ? "ready" : "cpu";
  } else {
    level = "browser";
  }

  return {
    hardware,
    hasDependency: Boolean(source),
    level,
    backend,
    vramGb,
    ramGb,
    vramShort,
    ramShort,
    vendorMismatch: mismatch,
  };
}
