import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api } from "../api/client";
import type {
  DependenciesStatus,
  FileMeta,
  JobSummary,
  ToolsConfig,
  ViewerPrefs,
} from "../types";

export interface ToastItem {
  id: number;
  kind: "ok" | "error" | "info";
  message: string;
}

type ValuesMap = Record<string, Record<string, unknown>>;
type FilesMap = Record<string, Record<string, FileMeta>>;

interface WorkspaceContextValue {
  config: ToolsConfig | null;
  loadingConfig: boolean;
  configError: string | null;

  toolId: string | null;
  setToolId: (toolId: string) => void;

  getValue: (toolId: string, field: string) => unknown;
  setValue: (toolId: string, field: string, value: unknown) => void;
  getFile: (toolId: string, field: string) => FileMeta | undefined;
  setFile: (toolId: string, field: string, meta: FileMeta | null) => void;
  getRandomSeed: (toolId: string) => boolean;
  setRandomSeed: (toolId: string, value: boolean) => void;

  viewerPrefs: ViewerPrefs;
  setViewerPref: <K extends keyof ViewerPrefs>(key: K, value: ViewerPrefs[K]) => void;

  jobs: JobSummary[];
  refreshJobs: () => Promise<void>;
  favorites: Record<string, boolean>;
  toggleFavorite: (jobId: string) => void;
  deleteJob: (jobId: string, deleteFiles: boolean) => Promise<boolean>;
  cancelJob: (jobId: string) => Promise<void>;

  selectedJobId: string | null;
  selectedAssetKey: string | null;
  selectJob: (
    jobId: string | null,
    opts?: { switchTool?: boolean; assetKey?: string; preserveForm?: boolean }
  ) => void;

  formJobId: string | null;
  formLocked: boolean;
  formRestoring: boolean;
  clearToolForm: (toolId: string) => void;

  historyOpen: boolean;
  setHistoryOpen: (open: boolean) => void;

  configOpen: boolean;
  toggleConfig: () => void;
  assetsOpen: boolean;
  toggleAssets: () => void;

  lightbox: { url: string; name: string } | null;
  openLightbox: (url: string, name: string) => void;
  closeLightbox: () => void;

  dependencies: DependenciesStatus | null;
  dependenciesLoading: boolean;
  dependenciesError: string | null;
  refreshDependencies: () => Promise<void>;
  installDependency: (
    id: string,
    opts?: { parts?: string | string[]; token?: string; mirror?: boolean }
  ) => Promise<DependenciesStatus>;
  removeDependency: (id: string, parts?: string | string[]) => Promise<DependenciesStatus>;
  cancelDependency: (id: string) => Promise<DependenciesStatus>;
  /** null enquanto o primeiro status ainda não chegou (não filtra ferramentas). */
  toolReadiness: Record<string, boolean> | null;
  isToolReady: (toolId: string) => boolean;

  settingsOpen: boolean;
  settingsTab: "general" | "tools";
  setSettingsTab: (tab: "general" | "tools") => void;
  openSettings: (tab?: "general" | "tools") => void;
  closeSettings: () => void;

  toasts: ToastItem[];
  toast: (message: string, kind?: ToastItem["kind"]) => void;
  dismissToast: (id: number) => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

const TOOL_KEY = "aigametools.tool";

const DEFAULT_VIEWER_PREFS: ViewerPrefs = {
  auto_rotate: true,
  wireframe: false,
  skeleton: false,
  grid: true,
  lighting: "studio",
  shading: "textured",
  projection: "perspective",
};

function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* ignore */
  }
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<ToolsConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [configError, setConfigError] = useState<string | null>(null);

  const [toolId, setToolIdState] = useState<string | null>(() => readStorage(TOOL_KEY));
  const [valuesRef, setValuesRef] = useState<ValuesMap>({});
  const [filesRef, setFilesRef] = useState<FilesMap>({});
  const [randomSeeds, setRandomSeeds] = useState<Record<string, boolean>>({});
  const [viewerPrefs, setViewerPrefs] = useState<ViewerPrefs>(DEFAULT_VIEWER_PREFS);
  const [favorites, setFavorites] = useState<Record<string, boolean>>({});

  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [selectedAssetKey, setSelectedAssetKey] = useState<string | null>(null);
  const [formJobId, setFormJobId] = useState<string | null>(null);
  const [formRestoring, setFormRestoring] = useState(false);
  const formSeqRef = useRef(0);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [configOpen, setConfigOpen] = useState(true);
  const [assetsOpen, setAssetsOpen] = useState(true);
  const [dependencies, setDependencies] = useState<DependenciesStatus | null>(null);
  const [dependenciesLoading, setDependenciesLoading] = useState(true);
  const [dependenciesError, setDependenciesError] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTabState] = useState<"general" | "tools">("general");
  const [lightbox, setLightbox] = useState<{ url: string; name: string } | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastSeq = useRef(0);

  const toggleConfig = useCallback(() => {
    setConfigOpen((value) => {
      const next = !value;
      void api.updateUiState({ sidebars: { config: next } }).catch(() => undefined);
      return next;
    });
  }, []);

  const toggleAssets = useCallback(() => {
    setAssetsOpen((value) => {
      const next = !value;
      void api.updateUiState({ sidebars: { assets: next } }).catch(() => undefined);
      return next;
    });
  }, []);

  const toast = useCallback((message: string, kind: ToastItem["kind"] = "info") => {
    const id = ++toastSeq.current;
    setToasts((current) => [...current.slice(-4), { id, kind, message }]);
    window.setTimeout(() => {
      setToasts((current) => current.filter((item) => item.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((current) => current.filter((item) => item.id !== id));
  }, []);

  const refreshJobs = useCallback(async () => {
    try {
      setJobs(await api.listJobs());
    } catch {
      /* transient; next tick retries */
    }
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const data = await api.getTools();
        const uiState = await api.getUiState().catch(() => null);
        if (!alive) return;
        setConfig(data);
        if (uiState) {
          setConfigOpen(uiState.sidebars.config);
          setAssetsOpen(uiState.sidebars.assets);
          setRandomSeeds(uiState.random_seed || {});
          setViewerPrefs({ ...DEFAULT_VIEWER_PREFS, ...(uiState.viewer || {}) });
          setFavorites(uiState.favorites || {});
        }
      } catch (error) {
        if (!alive) return;
        setConfigError(error instanceof Error ? error.message : String(error));
      } finally {
        if (alive) setLoadingConfig(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  // Global queue polling — keeps topbar badges, queue panel and history fresh.
  useEffect(() => {
    if (loadingConfig) return;
    let timer: number | undefined;
    const tick = () => {
      refreshJobs().finally(() => {
        timer = window.setTimeout(tick, 2500);
      });
    };
    tick();
    return () => window.clearTimeout(timer);
  }, [loadingConfig, refreshJobs]);

  const refreshDependencies = useCallback(async () => {
    setDependenciesLoading(true);
    try {
      const data = await api.listDependencies();
      setDependencies(data);
      setDependenciesError(null);
    } catch (error) {
      setDependenciesError(error instanceof Error ? error.message : String(error));
    } finally {
      setDependenciesLoading(false);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const data = await api.listDependencies();
        if (!alive) return;
        setDependencies(data);
        setDependenciesError(null);
      } catch (error) {
        if (!alive) return;
        setDependenciesError(error instanceof Error ? error.message : String(error));
      } finally {
        if (alive) setDependenciesLoading(false);
      }
    };
    void tick();
    const timer = window.setInterval(tick, 2000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const installDependency = useCallback(
    async (
      id: string,
      opts: { parts?: string | string[]; token?: string; mirror?: boolean } = {}
    ) => {
      const data = await api.installDependency(id, opts);
      setDependencies(data);
      setDependenciesError(null);
      return data;
    },
    []
  );

  const removeDependency = useCallback(
    async (id: string, parts: string | string[] = "all") => {
      const data = await api.removeDependency(id, parts);
      setDependencies(data);
      setDependenciesError(null);
      return data;
    },
    []
  );

  const cancelDependency = useCallback(async (id: string) => {
    const data = await api.cancelDependency(id);
    setDependencies(data);
    setDependenciesError(null);
    return data;
  }, []);

  const toolReadiness = useMemo<Record<string, boolean> | null>(() => {
    if (!dependencies) return null;
    const map: Record<string, boolean> = {};
    for (const dep of dependencies.tools || []) {
      const ready = dep.status === "installed" || dep.status === "embedded";
      for (const tool of dep.ui_tools || []) {
        map[tool] = (map[tool] ?? true) && ready;
      }
    }
    return map;
  }, [dependencies]);

  const isToolReady = useCallback(
    (id: string) => !toolReadiness || toolReadiness[id] !== false,
    [toolReadiness]
  );

  const selectableToolIds = useMemo(() => {
    if (!config) return [];
    const ids: string[] = [];
    const seen = new Set<string>();
    for (const category of config.categories || []) {
      for (const id of category.tools || []) {
        if (seen.has(id)) continue;
        const tool = config.tools?.[id];
        if (!tool || tool.ui?.hidden) continue;
        if (!isToolReady(id)) continue;
        seen.add(id);
        ids.push(id);
      }
    }
    return ids;
  }, [config, isToolReady]);

  const openSettings = useCallback((tab: "general" | "tools" = "general") => {
    setSettingsTabState(tab);
    setSettingsOpen(true);
  }, []);
  const closeSettings = useCallback(() => setSettingsOpen(false), []);
  const setSettingsTab = useCallback((tab: "general" | "tools") => {
    setSettingsTabState(tab);
  }, []);

  const setToolId = useCallback(
    (next: string) => {
      const changed = next !== toolId;
      setToolIdState(next);
      writeStorage(TOOL_KEY, next);
      if (config?.tools?.[next]?.ui?.client) {
        setSelectedJobId(null);
        setSelectedAssetKey(null);
      }
      if (changed) {
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
      }
    },
    [config, toolId]
  );

  const getValue = useCallback(
    (id: string, field: string) => valuesRef[id]?.[field],
    [valuesRef]
  );
  const setValue = useCallback((id: string, field: string, value: unknown) => {
    setValuesRef((current) => ({
      ...current,
      [id]: { ...current[id], [field]: value },
    }));
  }, []);

  const getRandomSeed = useCallback(
    (id: string) => randomSeeds[id] ?? true,
    [randomSeeds]
  );
  const setRandomSeed = useCallback((id: string, value: boolean) => {
    setRandomSeeds((current) => ({ ...current, [id]: value }));
    void api.updateUiState({ random_seed: { [id]: value } }).catch(() => undefined);
  }, []);

  const setViewerPref = useCallback(
    <K extends keyof ViewerPrefs>(key: K, value: ViewerPrefs[K]) => {
      setViewerPrefs((current) => ({ ...current, [key]: value }));
      void api.updateUiState({ viewer: { [key]: value } as Partial<ViewerPrefs> }).catch(
        () => undefined
      );
    },
    []
  );

  const toggleFavorite = useCallback(
    (jobId: string) => {
      const nextValue = !favorites[jobId];
      const next = { ...favorites };
      if (nextValue) next[jobId] = true;
      else delete next[jobId];
      setFavorites(next);
      void api.updateUiState({ favorites: { [jobId]: nextValue } }).catch((error) => {
        setFavorites((current) => {
          const reverted = { ...current };
          if (favorites[jobId]) reverted[jobId] = true;
          else delete reverted[jobId];
          return reverted;
        });
        toast(
          `Falha ao favoritar job: ${error instanceof Error ? error.message : error}`,
          "error"
        );
      });
    },
    [favorites, toast]
  );

  const cancelJob = useCallback(
    async (jobId: string) => {
      try {
        await api.cancelJob(jobId);
        toast("Cancelamento solicitado.", "info");
        await refreshJobs();
      } catch (error) {
        toast(error instanceof Error ? error.message : String(error), "error");
      }
    },
    [refreshJobs, toast]
  );

  const deleteJob = useCallback(
    async (jobId: string, deleteFiles: boolean) => {
      try {
        await api.deleteJob(jobId, deleteFiles);
        setFavorites((current) => {
          if (!(jobId in current)) return current;
          const next = { ...current };
          delete next[jobId];
          return next;
        });
        if (selectedJobId === jobId) {
          setSelectedJobId(null);
          setSelectedAssetKey(null);
          setHistoryOpen(false);
        }
        if (selectedJobId === jobId || formJobId === jobId) {
          formSeqRef.current += 1;
          setFormJobId(null);
          setFormRestoring(false);
        }
        await refreshJobs();
        toast("Job removido.", "ok");
        return true;
      } catch (error) {
        toast(
          `Falha ao remover job: ${error instanceof Error ? error.message : error}`,
          "error"
        );
        return false;
      }
    },
    [formJobId, refreshJobs, selectedJobId, toast]
  );

  const getFile = useCallback((id: string, field: string) => filesRef[id]?.[field], [filesRef]);
  const setFile = useCallback((id: string, field: string, meta: FileMeta | null) => {
    setFilesRef((current) => {
      const toolFiles = { ...(current[id] || {}) };
      if (meta) toolFiles[field] = meta;
      else delete toolFiles[field];
      return { ...current, [id]: toolFiles };
    });
  }, []);

  const clearToolForm = useCallback(
    (toolIdToClear: string) => {
      formSeqRef.current += 1;
      setFormJobId(null);
      setFormRestoring(false);
      const tool = config?.tools?.[toolIdToClear];
      if (!tool) return;
      const nextValues: Record<string, unknown> = {};
      const fileFields = (tool.fields || []).filter((field) => field.type === "file");
      for (const field of tool.fields || []) {
        if (field.type === "file") continue;
        if (field.type === "checkbox") nextValues[field.name] = field.default === true;
        else if (field.default !== undefined) nextValues[field.name] = field.default;
        else nextValues[field.name] = "";
      }
      setValuesRef((current) => ({
        ...current,
        [toolIdToClear]: nextValues,
      }));
      setFilesRef((current) => {
        const toolFiles = { ...(current[toolIdToClear] || {}) };
        for (const field of fileFields) {
          const meta = toolFiles[field.name];
          if (meta?.blobUrl?.startsWith("blob:")) URL.revokeObjectURL(meta.blobUrl);
          delete toolFiles[field.name];
        }
        return { ...current, [toolIdToClear]: toolFiles };
      });
    },
    [config]
  );

  const restoreFormFromJob = useCallback(
    async (jobId: string, tool: NonNullable<ToolsConfig["tools"][string]>) => {
      const seq = ++formSeqRef.current;
      setFormJobId(jobId);
      setFormRestoring(true);
      try {
        const snapshot = await api.getJob(jobId).catch(() => null);
        const summary = jobs.find((item) => item.id === jobId) || null;
        const values = {
          ...((summary?.values as Record<string, unknown> | undefined) || {}),
          ...((snapshot?.values as Record<string, unknown> | undefined) || {}),
        } as Record<string, unknown>;
        const restoredFiles = new Map<string, FileMeta | null>();
        for (const field of tool.fields || []) {
          if (field.type !== "file") continue;
          const raw = values[field.name];
          if (typeof raw !== "string" || !raw.trim()) {
            restoredFiles.set(field.name, null);
            continue;
          }
          const url = `/api/jobs/${encodeURIComponent(jobId)}/inputs/${encodeURIComponent(field.name)}`;
          const response = await fetch(url);
          if (!response.ok) {
            throw new Error(
              `falha ao carregar ${field.label || field.name} (HTTP ${response.status})`
            );
          }
          const blob = await response.blob();
          const rawName = raw.split("/").pop() || field.name;
          const filename = rawName.replace(/^[0-9a-f]{32}-/i, "") || rawName;
          const upload = await api.upload(blob, filename);
          restoredFiles.set(field.name, {
            path: upload.path,
            name: upload.name,
            size: upload.size,
            blobUrl: URL.createObjectURL(blob),
          });
        }
        if (seq !== formSeqRef.current) return;
        const nextValues: Record<string, unknown> = {};
        for (const field of tool.fields || []) {
          if (field.type === "file") continue;
          const value = values[field.name];
          if (value !== undefined) nextValues[field.name] = value;
          else if (field.type === "checkbox") nextValues[field.name] = field.default === true;
          else if (field.default !== undefined) nextValues[field.name] = field.default;
          else nextValues[field.name] = "";
        }
        setValuesRef((current) => ({
          ...current,
          [tool.id]: nextValues,
        }));
        setFilesRef((current) => {
          const toolFiles = { ...(current[tool.id] || {}) };
          for (const field of tool.fields || []) {
            if (field.type !== "file") continue;
            const previous = toolFiles[field.name];
            if (previous?.blobUrl?.startsWith("blob:")) URL.revokeObjectURL(previous.blobUrl);
            const restored = restoredFiles.get(field.name);
            if (restored) toolFiles[field.name] = restored;
            else delete toolFiles[field.name];
          }
          return { ...current, [tool.id]: toolFiles };
        });
        setFormRestoring(false);
      } catch (error) {
        if (seq !== formSeqRef.current) return;
        setFormRestoring(false);
        setFormJobId(null);
        toast(
          `Falha ao restaurar parâmetros do asset: ${error instanceof Error ? error.message : error}`,
          "error"
        );
      }
    },
    [jobs, toast]
  );

  const selectJob = useCallback(
    (
      jobId: string | null,
      opts?: { switchTool?: boolean; assetKey?: string; preserveForm?: boolean }
    ) => {
      const job = jobId ? jobs.find((item) => item.id === jobId) : null;
      if (jobId && opts?.preserveForm) {
        setSelectedJobId(jobId);
        setSelectedAssetKey(opts?.assetKey ?? null);
        setHistoryOpen(false);
        formSeqRef.current += 1;
        setFormRestoring(false);
        setFormJobId(jobId);
        return;
      }
      if (jobId && opts?.switchTool && job) {
        setToolId(job.tool);
      }
      setSelectedJobId(jobId);
      setSelectedAssetKey(jobId ? opts?.assetKey ?? null : null);
      setHistoryOpen(false);
      if (!jobId) {
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
        return;
      }
      const tool = job ? config?.tools?.[job.tool] : null;
      if (job && tool && !tool.ui?.client) {
        if (toolId !== job.tool) setToolId(job.tool);
        void restoreFormFromJob(job.id, tool);
      } else {
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
      }
    },
    [config, jobs, restoreFormFromJob, setToolId, toolId]
  );

  const openLightbox = useCallback((url: string, name: string) => setLightbox({ url, name }), []);
  const closeLightbox = useCallback(() => setLightbox(null), []);

  // Initialize form defaults once the catalog arrives (mirrors the CLI defaults
  // the old UI used to send explicitly).
  useEffect(() => {
    if (!config) return;
    setValuesRef((current) => {
      let changed = false;
      const next: typeof current = { ...current };
      for (const tool of Object.values(config.tools || {})) {
        const toolValues: Record<string, unknown> = { ...(next[tool.id] || {}) };
        for (const field of tool.fields || []) {
          if (toolValues[field.name] !== undefined) continue;
          if (field.type === "checkbox") {
            toolValues[field.name] = field.default === true;
            changed = true;
          } else if (field.default !== undefined) {
            toolValues[field.name] = field.default;
            changed = true;
          }
        }
        if (changed) next[tool.id] = toolValues;
      }
      return changed ? next : current;
    });
  }, [config]);

  // Pick a sane, dependency-ready default tool once config/readiness arrive.
  useEffect(() => {
    if (!config) return;
    if (
      toolId === "model3d.create" &&
      config.tools?.["model3d.shape"] &&
      isToolReady("model3d.shape")
    ) {
      setToolId("model3d.shape");
      return;
    }
    const invalid = !toolId || !config.tools?.[toolId] || !isToolReady(toolId);
    if (!invalid) return;
    const first = selectableToolIds[0];
    if (first) {
      if (toolId !== first) setToolId(first);
      return;
    }
    if (toolId) {
      setToolIdState(null);
      try {
        localStorage.removeItem(TOOL_KEY);
      } catch {
        /* ignore */
      }
      formSeqRef.current += 1;
      setFormJobId(null);
      setFormRestoring(false);
    }
  }, [config, toolId, selectableToolIds, isToolReady, setToolId]);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      config,
      loadingConfig,
      configError,
      toolId,
      setToolId,
      getValue,
      setValue,
      getFile,
      setFile,
      getRandomSeed,
      setRandomSeed,
      viewerPrefs,
      setViewerPref,
      jobs,
      refreshJobs,
      favorites,
      toggleFavorite,
      deleteJob,
      cancelJob,
      selectedJobId,
      selectedAssetKey,
      selectJob,
      formJobId,
      formLocked: formJobId !== null || formRestoring,
      formRestoring,
      clearToolForm,
      historyOpen,
      setHistoryOpen,
      configOpen,
      toggleConfig,
      assetsOpen,
      toggleAssets,
      lightbox,
      openLightbox,
      closeLightbox,
      dependencies,
      dependenciesLoading,
      dependenciesError,
      refreshDependencies,
      installDependency,
      removeDependency,
      cancelDependency,
      toolReadiness,
      isToolReady,
      settingsOpen,
      settingsTab,
      setSettingsTab,
      openSettings,
      closeSettings,
      toasts,
      toast,
      dismissToast,
    }),
    [
      config,
      loadingConfig,
      configError,
      toolId,
      setToolId,
      getValue,
      setValue,
      getFile,
      setFile,
      getRandomSeed,
      setRandomSeed,
      viewerPrefs,
      setViewerPref,
      jobs,
      refreshJobs,
      favorites,
      toggleFavorite,
      deleteJob,
      cancelJob,
      selectedJobId,
      selectedAssetKey,
      selectJob,
      formJobId,
      formRestoring,
      clearToolForm,
      historyOpen,
      configOpen,
      toggleConfig,
      assetsOpen,
      toggleAssets,
      lightbox,
      openLightbox,
      closeLightbox,
      dependencies,
      dependenciesLoading,
      dependenciesError,
      refreshDependencies,
      installDependency,
      removeDependency,
      cancelDependency,
      toolReadiness,
      isToolReady,
      settingsOpen,
      settingsTab,
      setSettingsTab,
      openSettings,
      closeSettings,
      toasts,
      toast,
      dismissToast,
    ]
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace(): WorkspaceContextValue {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error("useWorkspace deve ser usado dentro de WorkspaceProvider");
  return context;
}

export function useTool(toolId: string | null) {
  const { config } = useWorkspace();
  return useMemo(() => (toolId && config ? config.tools[toolId] || null : null), [config, toolId]);
}

export { readStorage, writeStorage };
