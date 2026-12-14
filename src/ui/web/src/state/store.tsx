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

export type AssetsTab = "assets" | "details";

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
  setViewerPref: (key: keyof ViewerPrefs, value: boolean) => void;

  jobs: JobSummary[];
  refreshJobs: () => Promise<void>;

  selectedJobId: string | null;
  selectedAssetKey: string | null;
  selectJob: (
    jobId: string | null,
    opts?: { switchTool?: boolean; assetKey?: string }
  ) => void;

  historyOpen: boolean;
  setHistoryOpen: (open: boolean) => void;

  configOpen: boolean;
  toggleConfig: () => void;
  assetsOpen: boolean;
  toggleAssets: () => void;
  assetsTab: AssetsTab;
  setAssetsTab: (tab: AssetsTab) => void;

  lightbox: { url: string; name: string } | null;
  openLightbox: (url: string, name: string) => void;
  closeLightbox: () => void;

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

  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [selectedAssetKey, setSelectedAssetKey] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [configOpen, setConfigOpen] = useState(true);
  const [assetsOpen, setAssetsOpen] = useState(true);
  const [assetsTab, setAssetsTabState] = useState<AssetsTab>("assets");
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

  const setAssetsTab = useCallback((tab: AssetsTab) => {
    setAssetsTabState(tab);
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

  const setToolId = useCallback((next: string) => {
    setToolIdState(next);
    writeStorage(TOOL_KEY, next);
  }, []);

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

  const setViewerPref = useCallback((key: keyof ViewerPrefs, value: boolean) => {
    setViewerPrefs((current) => ({ ...current, [key]: value }));
    void api.updateUiState({ viewer: { [key]: value } }).catch(() => undefined);
  }, []);

  const getFile = useCallback((id: string, field: string) => filesRef[id]?.[field], [filesRef]);
  const setFile = useCallback((id: string, field: string, meta: FileMeta | null) => {
    setFilesRef((current) => {
      const toolFiles = { ...(current[id] || {}) };
      if (meta) toolFiles[field] = meta;
      else delete toolFiles[field];
      return { ...current, [id]: toolFiles };
    });
  }, []);

  const selectJob = useCallback(
    (jobId: string | null, opts?: { switchTool?: boolean; assetKey?: string }) => {
      setSelectedJobId(jobId);
      setSelectedAssetKey(jobId ? opts?.assetKey ?? null : null);
      if (jobId && opts?.switchTool) {
        const job = jobs.find((item) => item.id === jobId);
        if (job) setToolId(job.tool);
      }
      // A aba do painel de assets NÃO muda automaticamente: só por clique do
      // usuário (Assets fica ativo ao selecionar; Detalhes é escolha explícita).
      setHistoryOpen(false);
    },
    [jobs, setToolId]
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

  // Pick a sane default tool once config arrives.
  useEffect(() => {
    if (!config) return;
    const first = config.categories?.[0]?.tools?.[0] || Object.keys(config.tools || {})[0];
    if (toolId === "model3d.create" && config.tools?.["model3d.shape"]) {
      setToolId("model3d.shape");
      return;
    }
    if (!toolId || !config.tools?.[toolId]) {
      if (first) setToolId(first);
    }
  }, [config, toolId, setToolId]);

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
      selectedJobId,
      selectedAssetKey,
      selectJob,
      historyOpen,
      setHistoryOpen,
      configOpen,
      toggleConfig,
      assetsOpen,
      toggleAssets,
      assetsTab,
      setAssetsTab,
      lightbox,
      openLightbox,
      closeLightbox,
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
      selectedJobId,
      selectedAssetKey,
      selectJob,
      historyOpen,
      configOpen,
      toggleConfig,
      assetsOpen,
      toggleAssets,
      assetsTab,
      setAssetsTab,
      lightbox,
      openLightbox,
      closeLightbox,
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
