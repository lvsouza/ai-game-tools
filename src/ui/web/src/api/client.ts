import { readStoredLocale } from "../i18n";
import type {
  DependenciesStatus,
  HealthInfo,
  JobSnapshot,
  JobSummary,
  PromptDefaults,
  SystemMetrics,
  ToolsConfig,
  UiState,
  UpdateInfo,
  UploadResult,
} from "../types";

function acceptLanguage(): string {
  return readStoredLocale() ?? "en";
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Accept-Language")) headers.set("Accept-Language", acceptLanguage());
  const response = await fetch(path, { ...init, headers });
  const text = await response.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text };
  }
  if (!response.ok) {
    const message =
      (data as { error?: string })?.error || `HTTP ${response.status}`;
    throw new ApiError(message, response.status);
  }
  return data as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
}

export const api = {
  getTools: async () => {
    const config = await request<ToolsConfig>("/api/tools");
    // The backend serves tools.json without the `id` field on objects (the
    // dict key is the id). Normalize it here for the whole frontend.
    const tools: ToolsConfig["tools"] = {};
    for (const [key, tool] of Object.entries(config.tools || {})) {
      tools[key] = { ...tool, id: (tool as { id?: string }).id || key };
    }
    return { ...config, tools };
  },

  getUiState: () => request<UiState>("/api/ui-state"),

  updateUiState: (patch: {
    sidebars?: Partial<UiState["sidebars"]>;
    random_seed?: Record<string, boolean>;
    viewer?: Partial<UiState["viewer"]>;
    favorites?: Record<string, boolean>;
    naming?: Partial<UiState["naming"]>;
    prompts?: {
      naming?: Partial<UiState["prompts"]["naming"]>;
      translate?: string;
      improve?: Record<string, string>;
    };
    language?: UiState["language"];
    onboarding?: Partial<UiState["onboarding"]>;
  }) => post<UiState>("/api/ui-state", patch),

  getPromptDefaults: () => request<PromptDefaults>("/api/prompts/defaults"),

  getVegetationCatalog: (params: Record<string, string | number | undefined> = {}) => {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") query.set(key, String(value));
    }
    const suffix = query.toString();
    return request<import("../types").VegetationCatalogResponse>(
      `/api/vegetation/catalog${suffix ? `?${suffix}` : ""}`
    );
  },

  getVegetationSchema: (species?: string) => {
    const query = species ? `?species=${encodeURIComponent(species)}` : "";
    return request<import("../types").VegetationSchema>(`/api/vegetation/schema${query}`);
  },

  getVegetationPreset: (species: string) =>
    request<import("../types").VegetationSchema>(
      `/api/vegetation/preset?species=${encodeURIComponent(species)}`
    ),

  getCharacterCatalog: () =>
    request<import("../types").CharacterCatalog>("/api/character/catalog"),

  getHealth: () => request<HealthInfo>("/api/health"),

  getSystemMetrics: () => request<SystemMetrics>("/api/system"),

  getUpdate: () => request<UpdateInfo>("/api/update"),

  listDependencies: (since?: number) =>
    request<DependenciesStatus>(
      `/api/dependencies${typeof since === "number" ? `?since=${since}` : ""}`
    ),

  installDependency: (
    id: string,
    opts: { parts?: string | string[]; token?: string } = {}
  ) =>
    post<DependenciesStatus>(`/api/dependencies/${encodeURIComponent(id)}/install`, {
      parts: opts.parts ?? "all",
      token: opts.token || undefined,
    }),

  removeDependency: (id: string, parts: string | string[] = "all", purge = false) =>
    post<DependenciesStatus>(`/api/dependencies/${encodeURIComponent(id)}/remove`, {
      parts,
      purge,
    }),

  cancelDependency: (id: string) =>
    post<DependenciesStatus>(`/api/dependencies/${encodeURIComponent(id)}/cancel`, {}),

  cancelOperation: (opId: string) =>
    post<DependenciesStatus>(
      `/api/dependencies/operations/${encodeURIComponent(opId)}/cancel`,
      {}
    ),

  pauseOperation: (opId: string) =>
    post<DependenciesStatus>(
      `/api/dependencies/operations/${encodeURIComponent(opId)}/pause`,
      {}
    ),

  resumeOperation: (opId: string) =>
    post<DependenciesStatus>(
      `/api/dependencies/operations/${encodeURIComponent(opId)}/resume`,
      {}
    ),

  pauseDependency: (id: string) =>
    post<DependenciesStatus>(`/api/dependencies/${encodeURIComponent(id)}/pause`, {}),

  resumeDependency: (id: string) =>
    post<DependenciesStatus>(`/api/dependencies/${encodeURIComponent(id)}/resume`, {}),

  translatePrompt: (payload: { text: string; tool_id?: string; field?: string }) =>
    post<{ ok: boolean; text: string }>("/api/prompts/translate", payload).then(
      (data) => data.text
    ),

  improvePrompt: (payload: { text: string; tool_id: string; field: string }) =>
    post<{ ok: boolean; text: string; provider?: string }>("/api/prompts/improve", payload).then(
      (data) => data.text
    ),

  listJobs: () =>
    request<{ jobs: JobSummary[] }>("/api/jobs").then((data) => data.jobs),

  /** History page paginated on the server (terminal jobs only). */
  listJobsPage: (limit: number, offset: number) =>
    request<{ jobs: JobSummary[]; total: number }>(
      `/api/jobs?limit=${limit}&offset=${offset}&terminal=1`
    ),

  /** Assets grid page already filtered/paginated by the server. */
  listAssetJobsPage: (
    limit: number,
    offset: number,
    filter: string = "",
    favoritesOnly: boolean = false
  ) =>
    request<{ jobs: JobSummary[]; total: number }>(
      `/api/assets?limit=${limit}&offset=${offset}&filter=${encodeURIComponent(filter)}&favorites=${
        favoritesOnly ? 1 : 0
      }`
    ),

  getJob: (id: string, since = 0) =>
    request<JobSnapshot>(`/api/jobs/${encodeURIComponent(id)}?since=${since}`),

  getArdyEditor: (id: string) =>
    request<{
      jobId: string;
      targetPath: string;
      targetMeta?: { path?: string; name?: string; size?: number };
      fps: number;
      editorState: import("../ardy/types").ArdyEditorState;
      settings?: Record<string, unknown>;
      viewMode?: "editor" | "preview";
      editorOpen?: boolean;
      updatedAt?: number;
      variations: import("../ardy/types").ArdyJobVariation[];
      artifacts: import("../types").Artifact[];
      status: string;
    }>(`/api/jobs/${encodeURIComponent(id)}/ardy-editor`),

  saveArdyEditor: (
    id: string,
    payload: Record<string, unknown>,
    keepalive = false
  ): Promise<{ ok: boolean; updatedAt?: number }> => {
    if (keepalive) {
      return fetch(`/api/jobs/${encodeURIComponent(id)}/ardy-editor`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          "Accept-Language": acceptLanguage(),
        },
        body: JSON.stringify(payload),
        keepalive: true,
      }).then(() => ({ ok: true })).catch(() => ({ ok: false }));
    }
    return request<{ ok: boolean; updatedAt?: number }>(
      `/api/jobs/${encodeURIComponent(id)}/ardy-editor`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
  },

  createJob: (payload: { tool: string; values: Record<string, unknown>; advanced: string }) =>
    post<JobSnapshot>("/api/jobs", payload),

  appendVariation: (
    jobId: string,
    payload: { values: Record<string, unknown>; advanced?: string }
  ) =>
    post<JobSnapshot>(`/api/jobs/${encodeURIComponent(jobId)}/variations`, {
      values: payload.values,
      advanced: payload.advanced || "",
    }),

  cancelJob: (id: string) =>
    post<JobSnapshot>(`/api/jobs/${encodeURIComponent(id)}/cancel`, {}),

  deleteArdyAnimation: async (
    jobId: string,
    animationId: string
  ): Promise<JobSnapshot> =>
    request<JobSnapshot>(
      `/api/jobs/${encodeURIComponent(jobId)}/ardy-animations/${encodeURIComponent(
        animationId
      )}`,
      { method: "DELETE" }
    ),

  deleteJob: async (id: string, deleteFiles = true): Promise<void> => {
    await request<{ ok: boolean }>(
      `/api/jobs/${encodeURIComponent(id)}?delete_files=${deleteFiles ? 1 : 0}`,
      { method: "DELETE" }
    );
  },

  upload: async (
    file: File | Blob,
    filename: string,
    target?: { toolId?: string; fieldName?: string }
  ): Promise<UploadResult> => {
    const params = new URLSearchParams();
    if (target?.toolId) params.set("tool", target.toolId);
    if (target?.fieldName) params.set("field", target.fieldName);
    const query = params.toString();
    const response = await fetch(`/api/upload${query ? `?${query}` : ""}`, {
      method: "POST",
      headers: { "X-Filename": encodeURIComponent(filename), "Accept-Language": acceptLanguage() },
      body: file,
    });
    const text = await response.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { error: text };
    }
    if (!response.ok) {
      throw new Error((data as { error?: string })?.error || `HTTP ${response.status}`);
    }
    return data as UploadResult;
  },

  /** Reuses a file already produced by a job (artifact or input) as a form input. */
  attachAsset: (payload: {
    job_id: string;
    field?: string;
    index?: number;
    artifact?: string;
    target_tool?: string;
    target_field?: string;
  }) => post<UploadResult>("/api/assets/attach", payload),

  /** Save a browser-generated artifact (e.g. animated GLB) into history. */
  importArtifact: async (
    blob: Blob,
    filename: string,
    meta: Record<string, unknown> = {},
    toolId = "animation.create"
  ): Promise<JobSnapshot> => {
    const response = await fetch(
      `/api/artifacts?tool=${encodeURIComponent(toolId)}`,
      {
        method: "POST",
        headers: {
          "X-Filename": encodeURIComponent(filename),
          "X-Meta": encodeURIComponent(JSON.stringify(meta)),
          "Accept-Language": acceptLanguage(),
        },
        body: blob,
      }
    );
    const text = await response.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { error: text };
    }
    if (!response.ok) {
      throw new Error((data as { error?: string })?.error || `HTTP ${response.status}`);
    }
    return data as JobSnapshot;
  },

  listBonePresets: async (): Promise<BonePreset[]> => {
    const data = await request<{ presets: BonePreset[] }>("/api/presets/bonemap");
    return data.presets || [];
  },

  saveBonePreset: (preset: BonePreset) =>
    post<BonePreset>("/api/presets/bonemap", preset),

  deleteBonePreset: async (id: string): Promise<void> => {
    const response = await fetch(`/api/presets/bonemap/${encodeURIComponent(id)}`, {
      method: "DELETE",
      headers: { "Accept-Language": acceptLanguage() },
    });
    if (!response.ok) {
      const text = await response.text();
      throw new Error(text || `HTTP ${response.status}`);
    }
  },
};

export interface BonePreset {
  id: string;
  name: string;
  targetSkeleton: string;
  sourceSkeleton: string;
  map: Record<string, string>;
  updated?: string;
}

export function formatSize(bytes: number): string {
  const value = Number(bytes) || 0;
  if (value >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(2)} GB`;
  if (value >= 1024 ** 2) return `${(value / 1024 ** 2).toFixed(1)} MB`;
  if (value >= 1024) return `${(value / 1024).toFixed(0)} KB`;
  return `${value} B`;
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "--:--";
  const total = Math.floor(seconds);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "--";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(readStoredLocale() ?? "en", { dateStyle: "short", timeStyle: "short" });
}

export function elapsedSeconds(started: string | null, finished: string | null): number | null {
  if (!started) return null;
  const start = new Date(started).getTime();
  if (Number.isNaN(start)) return null;
  const end = finished ? new Date(finished).getTime() : Date.now();
  return Math.max(0, Math.round((end - start) / 1000));
}
