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
import { matchPath, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { ardyStore } from "../ardy/ardyStore";
import { audioEditorStore } from "../audio/audioEditorStore";
import {
  flushArdySession,
  jobSessionKey,
  readActivePointer,
  readLocalSession,
  saveLocalSession,
  sessionFromServer,
  writeActivePointer,
  type ArdyStoredSession,
} from "../ardy/session";
import {
  DEFAULT_LOCALE,
  detectBrowserLocale,
  normalizeLocale,
  readStoredLocale,
  storeLocale,
  translate,
  type Locale,
  type LocaleParams,
} from "../i18n";
import { applyToolsOverlay, type ToolsLocalizationOverlay } from "../i18n/tools";
import { restoreJobFileField } from "../utils/jobFiles";
import type {
  DependenciesStatus,
  FileMeta,
  JobSummary,
  ToolsConfig,
  ViewerPrefs,
  WorkspaceType,
} from "../types";

export interface ToastItem {
  id: number;
  kind: "ok" | "error" | "info";
  message: string;
}

type ValuesMap = Record<string, Record<string, unknown>>;
type FilesMap = Record<string, Record<string, FileMeta[]>>;

const EMPTY_FILES: FileMeta[] = [];

function revokeFileMeta(meta?: FileMeta | null): void {
  if (meta?.blobUrl?.startsWith("blob:")) URL.revokeObjectURL(meta.blobUrl);
}

interface WorkspaceContextValue {
  config: ToolsConfig | null;
  loadingConfig: boolean;
  configError: string | null;

  toolId: string | null;
  setToolId: (toolId: string, opts?: { preserveSelection?: boolean }) => void;
  activeType: string | null;
  setToolType: (typeId: string) => void;

  getValue: (toolId: string, field: string) => unknown;
  setValue: (toolId: string, field: string, value: unknown) => void;
  getFile: (toolId: string, field: string) => FileMeta | undefined;
  setFile: (toolId: string, field: string, meta: FileMeta | null) => void;
  getFiles: (toolId: string, field: string) => FileMeta[];
  setFiles: (toolId: string, field: string, metas: FileMeta[]) => void;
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
  openArdyEditorJob: (jobId: string) => Promise<void>;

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
    opts?: { parts?: string | string[]; token?: string }
  ) => Promise<DependenciesStatus>;
  removeDependency: (
    id: string,
    parts?: string | string[],
    purge?: boolean
  ) => Promise<DependenciesStatus>;
  cancelDependency: (id: string) => Promise<DependenciesStatus>;
  cancelOperation: (opId: string) => Promise<DependenciesStatus>;
  pauseDependency: (id: string) => Promise<DependenciesStatus>;
  resumeDependency: (id: string) => Promise<DependenciesStatus>;
  pauseOperation: (opId: string) => Promise<DependenciesStatus>;
  resumeOperation: (opId: string) => Promise<DependenciesStatus>;
  /** null until the first status arrives (does not filter tools). */
  toolReadiness: Record<string, boolean> | null;
  isToolReady: (toolId: string) => boolean;
  localaiReady: boolean;

  settingsOpen: boolean;
  settingsTab: SettingsTab;
  setSettingsTab: (tab: SettingsTab) => void;
  openSettings: (tab?: SettingsTab) => void;
  closeSettings: () => void;

  toasts: ToastItem[];
  toast: (message: string, kind?: ToastItem["kind"]) => void;
  dismissToast: (id: number) => void;

  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: string, params?: LocaleParams) => string;
  onboardingOpen: boolean;
  completeOnboarding: () => void;
  replayOnboarding: () => void;
  suggestedLocale: Locale | null;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export type SettingsToolsTab = "audio" | "image" | "3d" | "animation" | "other";

export type SettingsTab = "general" | "prompts" | SettingsToolsTab;

export function settingsToolsTabForCategory(category?: string): SettingsToolsTab {
  switch (category) {
    case "audio":
      return "audio";
    case "image":
      return "image";
    case "model3d":
    case "mesh":
    case "rig":
      return "3d";
    case "animation":
      return "animation";
    default:
      return "other";
  }
}

const TOOL_KEY = "aigametools.tool";
const TYPE_KEY = "aigametools.type";
const TOOLS_BY_TYPE_KEY = "aigametools.toolByType";

/** Bump to show the onboarding again after a major UI change. */
export const ONBOARDING_VERSION = 1;

function readToolMap(): Record<string, string> {
  const raw = readStorage(TOOLS_BY_TYPE_KEY);
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const result: Record<string, string> = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (typeof value === "string" && value) result[key] = value;
    }
    return result;
  } catch {
    return {};
  }
}

function decodeParam(value: string | undefined): string | null {
  if (!value) return null;
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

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
  const [baseConfig, setBaseConfig] = useState<ToolsConfig | null>(null);
  const [toolsOverlay, setToolsOverlay] = useState<ToolsLocalizationOverlay | null>(null);
  const [locale, setLocaleState] = useState<Locale>(() => readStoredLocale() ?? DEFAULT_LOCALE);
  const [onboarding, setOnboarding] = useState<{ done: boolean; version: number }>({
    done: false,
    version: 0,
  });
  const [suggestedLocale] = useState<Locale | null>(() => detectBrowserLocale());
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [configError, setConfigError] = useState<string | null>(null);

  const config = useMemo(
    () => (baseConfig ? applyToolsOverlay(baseConfig, toolsOverlay, locale) : null),
    [baseConfig, toolsOverlay, locale]
  );

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    storeLocale(next);
    void api.updateUiState({ language: next }).catch(() => undefined);
  }, []);

  const t = useCallback(
    (key: string, params?: LocaleParams) => translate(locale, key, params),
    [locale]
  );

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  useEffect(() => {
    if (locale !== "pt-BR" || toolsOverlay) return;
    let alive = true;
    fetch("/tools.pt-BR.json")
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (alive && data && typeof data === "object") {
          setToolsOverlay(data as ToolsLocalizationOverlay);
        }
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [locale, toolsOverlay]);

  const location = useLocation();
  const navigate = useNavigate();
  const [toolId, setToolIdState] = useState<string | null>(() => readStorage(TOOL_KEY));
  const [activeType, setActiveTypeState] = useState<string | null>(() => readStorage(TYPE_KEY));
  const lastToolsRef = useRef<Record<string, string> | null>(null);
  if (!lastToolsRef.current) lastToolsRef.current = readToolMap();
  const lastWrittenUrlRef = useRef<string | null>(null);
  const expectedFromUrlRef = useRef<{ waitingUrl: string; expectedUrl: string } | null>(null);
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
  const [settingsTab, setSettingsTabState] =
    useState<SettingsTab>("general");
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
      const next = await api.listJobs();
      setJobs((current) =>
        JSON.stringify(current) === JSON.stringify(next) ? current : next
      );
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
        setBaseConfig(data);
        if (uiState) {
          const serverLocale = normalizeLocale(uiState.language);
          if (serverLocale) {
            setLocaleState(serverLocale);
            storeLocale(serverLocale);
          } else if (readStoredLocale()) {
            void api
              .updateUiState({ language: readStoredLocale() as Locale })
              .catch(() => undefined);
          }
          if (uiState.onboarding) {
            setOnboarding({
              done: Boolean(uiState.onboarding.done),
              version: Number(uiState.onboarding.version) || 0,
            });
          }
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

  const depsBusyRef = useRef(false);
  useEffect(() => {
    depsBusyRef.current = Boolean(
      (dependencies?.operations && dependencies.operations.length > 0) ||
        (dependencies?.queue && dependencies.queue.length > 0)
    );
  }, [dependencies]);

  useEffect(() => {
    let alive = true;
    let timer = 0;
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
        if (alive) {
          setDependenciesLoading(false);
          const delay = document.hidden ? 10000 : depsBusyRef.current ? 1000 : 3000;
          timer = window.setTimeout(tick, delay);
        }
      }
    };
    void tick();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, []);

  const installDependency = useCallback(
    async (
      id: string,
      opts: { parts?: string | string[]; token?: string } = {}
    ) => {
      const data = await api.installDependency(id, opts);
      setDependencies(data);
      setDependenciesError(null);
      return data;
    },
    []
  );

  const removeDependency = useCallback(
    async (id: string, parts: string | string[] = "all", purge = false) => {
      const data = await api.removeDependency(id, parts, purge);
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

  const cancelOperation = useCallback(async (opId: string) => {
    const data = await api.cancelOperation(opId);
    setDependencies(data);
    setDependenciesError(null);
    return data;
  }, []);

  const pauseDependency = useCallback(async (id: string) => {
    const data = await api.pauseDependency(id);
    setDependencies(data);
    setDependenciesError(null);
    return data;
  }, []);

  const resumeDependency = useCallback(async (id: string) => {
    const data = await api.resumeDependency(id);
    setDependencies(data);
    setDependenciesError(null);
    return data;
  }, []);

  const pauseOperation = useCallback(async (opId: string) => {
    const data = await api.pauseOperation(opId);
    setDependencies(data);
    setDependenciesError(null);
    return data;
  }, []);

  const resumeOperation = useCallback(async (opId: string) => {
    const data = await api.resumeOperation(opId);
    setDependencies(data);
    setDependenciesError(null);
    return data;
  }, []);

  const toolReadiness = useMemo<Record<string, boolean> | null>(() => {
    if (!dependencies) return null;
    const tools = dependencies.tools || [];
    const byId = new Map(tools.map((dep) => [dep.id, dep]));
    const cache = new Map<string, boolean>();
    const isReady = (id: string, visiting: Set<string> = new Set()): boolean => {
      const cached = cache.get(id);
      if (cached !== undefined) return cached;
      if (visiting.has(id)) return true;
      const dep = byId.get(id);
      if (!dep) return false;
      if (dep.status !== "installed" && dep.status !== "embedded") {
        cache.set(id, false);
        return false;
      }
      visiting.add(id);
      const ready = (dep.requires || []).every((required) =>
        isReady(required, visiting)
      );
      visiting.delete(id);
      cache.set(id, ready);
      return ready;
    };
    const map: Record<string, boolean> = {};
    for (const dep of tools) {
      const ready = isReady(dep.id);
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

  const localaiReady = useMemo(() => {
    const tools = dependencies?.tools || [];
    const ready = (id: string) => {
      const dep = tools.find((item) => item.id === id);
      return Boolean(dep && (dep.status === "installed" || dep.status === "embedded"));
    };
    return ready("localai") && ready("qwen3");
  }, [dependencies]);

  const setActiveType = useCallback((typeId: string | null) => {
    setActiveTypeState(typeId);
    if (typeId) writeStorage(TYPE_KEY, typeId);
  }, []);

  const rememberToolForType = useCallback((typeId: string | null, id: string) => {
    if (!typeId) return;
    const current = lastToolsRef.current || {};
    if (current[typeId] === id) return;
    const next = { ...current, [typeId]: id };
    lastToolsRef.current = next;
    writeStorage(TOOLS_BY_TYPE_KEY, JSON.stringify(next));
  }, []);

  const typeForToolId = useCallback(
    (id: string | null): WorkspaceType | null => {
      if (!id || !config) return null;
      return (config.types || []).find((type) => type.tools.includes(id)) || null;
    },
    [config]
  );

  const selectableToolIds = useMemo(() => {
    if (!config) return [];
    const ids: string[] = [];
    const seen = new Set<string>();
    const ordered =
      config.types?.length
        ? config.types.flatMap((type) => type.tools || [])
        : (config.categories || []).flatMap((category) => category.tools || []);
    for (const id of ordered) {
      if (seen.has(id)) continue;
      const tool = config.tools?.[id];
      if (!tool || tool.ui?.hidden) continue;
      if (!isToolReady(id)) continue;
      seen.add(id);
      ids.push(id);
    }
    return ids;
  }, [config, isToolReady]);

  const openSettings = useCallback(
    (tab: SettingsTab = "general") => {
      setSettingsTabState(tab);
      setSettingsOpen(true);
    },
    []
  );
  const closeSettings = useCallback(() => setSettingsOpen(false), []);
  const setSettingsTab = useCallback((tab: SettingsTab) => {
    setSettingsTabState(tab);
  }, []);

  const setToolId = useCallback(
    (next: string, opts?: { preserveSelection?: boolean }) => {
      const changed = next !== toolId;
      setToolIdState(next);
      writeStorage(TOOL_KEY, next);
      const type = typeForToolId(next);
      if (type) {
        setActiveType(type.id);
        rememberToolForType(type.id, next);
      }
      if (config?.tools?.[next]?.ui?.client && !opts?.preserveSelection) {
        setSelectedJobId(null);
        setSelectedAssetKey(null);
      }
      if (changed) {
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
        if (
          toolId === "animation.ardy" &&
          next !== "animation.ardy" &&
          ardyStore.getSnapshot().viewMode === "editor"
        ) {
          ardyStore.setViewMode("preview");
          void flushArdySession();
        }
        if (toolId === "audio.editor" && next !== "audio.editor") {
          audioEditorStore.closeEditor();
        }
      }
    },
    [config, toolId, typeForToolId, setActiveType, rememberToolForType]
  );

  const setToolType = useCallback(
    (typeId: string) => {
      const type = config?.types?.find((item) => item.id === typeId);
      if (!type) return;
      const ready = type.tools.filter((id) => {
        const tool = config?.tools?.[id];
        return !!tool && !tool.ui?.hidden && isToolReady(id);
      });
      if (ready.length === 0) return;
      const remembered = (lastToolsRef.current || {})[typeId];
      const next = remembered && ready.includes(remembered) ? remembered : ready[0];
      setActiveType(typeId);
      if (next) setToolId(next, { preserveSelection: true });
    },
    [config, isToolReady, setActiveType, setToolId]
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
          t("Failed to favorite job: {error}", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      });
    },
    [favorites, t, toast]
  );

  const cancelJob = useCallback(
    async (jobId: string) => {
      try {
        await api.cancelJob(jobId);
        toast(t("Cancellation requested."), "info");
        await refreshJobs();
      } catch (error) {
        toast(error instanceof Error ? error.message : String(error), "error");
      }
    },
    [refreshJobs, t, toast]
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
        toast(t("Job removed."), "ok");
        return true;
      } catch (error) {
        toast(
          t("Failed to remove job: {error}", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
        return false;
      }
    },
    [formJobId, refreshJobs, selectedJobId, t, toast]
  );

  const getFiles = useCallback(
    (id: string, field: string) => filesRef[id]?.[field] ?? EMPTY_FILES,
    [filesRef]
  );
  const getFile = useCallback(
    (id: string, field: string) => filesRef[id]?.[field]?.[0],
    [filesRef]
  );
  const setFiles = useCallback((id: string, field: string, metas: FileMeta[]) => {
    setFilesRef((current) => {
      const toolFiles = { ...(current[id] || {}) };
      if (metas.length > 0) toolFiles[field] = metas;
      else delete toolFiles[field];
      return { ...current, [id]: toolFiles };
    });
  }, []);
  const setFile = useCallback(
    (id: string, field: string, meta: FileMeta | null) => {
      setFiles(id, field, meta ? [meta] : []);
    },
    [setFiles]
  );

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
          const files = toolFiles[field.name] || [];
          for (const meta of files) revokeFileMeta(meta);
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
        const restoredFiles = new Map<string, FileMeta[]>();
        for (const field of tool.fields || []) {
          if (field.type !== "file") continue;
          const restored = await restoreJobFileField(jobId, field.name, values[field.name]);
          if (restored.length > 0) restoredFiles.set(field.name, restored);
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
            const previous = toolFiles[field.name] || [];
            for (const meta of previous) revokeFileMeta(meta);
            const restored = restoredFiles.get(field.name);
            if (restored && restored.length > 0) toolFiles[field.name] = restored;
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
          t("Failed to restore asset parameters: {error}", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      }
    },
    [jobs, t, toast]
  );

  const selectJob = useCallback(
    (
      jobId: string | null,
      opts?: { switchTool?: boolean; assetKey?: string; preserveForm?: boolean }
    ) => {
      const job = jobId ? jobs.find((item) => item.id === jobId) : null;
      if (jobId) audioEditorStore.closeEditor();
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
      const isArdyEditorJob = Boolean(
        job &&
          job.tool === "animation.ardy" &&
          (job.ardy_editor || (job.variation_count || 0) > 0)
      );
      const isAudioEditorJob = job?.tool === "audio.editor";
      if (isArdyEditorJob || isAudioEditorJob) {
        // Editor jobs open as a preview; the editor restores its own session on demand.
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
      } else if (job && tool && !tool.ui?.client) {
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

  const openArdyEditorJob = useCallback(
    async (jobId: string) => {
      const tool = config?.tools?.["animation.ardy"];
      if (!tool) {
        toast(t("ARDY tool is not ready."), "error");
        return;
      }
      flushArdySession();
      try {
        const [data] = await Promise.all([
          api.getArdyEditor(jobId),
          api.getJob(jobId).catch(() => null),
        ]);
        const local = readLocalSession(jobSessionKey(jobId));
        let session: ArdyStoredSession | null = null;
        if (
          local &&
          (!data.updatedAt || Number(local.updatedAt) >= Number(data.updatedAt))
        ) {
          session = local;
        }
        if (!session) {
          session = sessionFromServer(jobId, data, "editor");
        }
        if (!session) throw new Error(t("Job has no editor state"));
        const excluded = new Set([
          "prompt",
          "batch",
          "variation",
          "animation",
          "editor_manifest",
          "append_job",
        ]);
        for (const field of tool.fields || []) {
          if (field.type === "file" || field.hidden || excluded.has(field.name)) continue;
          if (
            session.settings &&
            Object.prototype.hasOwnProperty.call(session.settings, field.name)
          ) {
            setValue("animation.ardy", field.name, session.settings[field.name]);
          }
        }
        const targetPath = session.targetPath || data.targetPath || "";
        const meta = session.targetMeta || data.targetMeta || {
          path: targetPath,
          name: targetPath.split("/").pop() || "model.glb",
          size: 0,
        };
        if (meta.path) {
          setFile("animation.ardy", "target", {
            path: meta.path,
            name: meta.name || meta.path.split("/").pop() || "model.glb",
            size: Number(meta.size) || 0,
            blobUrl: `/api/jobs/${encodeURIComponent(jobId)}/inputs/target`,
          });
        }
        setToolId("animation.ardy", { preserveSelection: true });
        setSelectedJobId(jobId);
        setSelectedAssetKey(null);
        setHistoryOpen(false);
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
        ardyStore.loadJobSession(
          targetPath,
          jobId,
          {
            version: 1,
            activeAnimationId: session.activeAnimationId,
            fps: session.fps,
            animations: session.animations,
            groundAlignment: session.groundAlignment,
          },
          session.fps,
          "editor",
          session.groundAlignment
        );
        const cleanSnapshot = ardyStore.getSnapshot();
        const resolvedMeta = {
          path: meta.path || targetPath,
          name: meta.name || meta.path?.split("/").pop() || "model.glb",
          size: Number(meta.size) || 0,
        };
        const storedSession: ArdyStoredSession = {
          version: 3,
          key: jobSessionKey(jobId),
          jobId,
          targetPath,
          targetMeta: resolvedMeta,
          settings: session.settings || {},
          fps: cleanSnapshot.fps,
          viewMode: "editor",
          editorOpen: true,
          activeAnimationId: cleanSnapshot.activeAnimationId,
          animations: cleanSnapshot.animations.map((animation) => ({
            ...animation,
            playing: false,
          })),
          groundAlignment: { ...cleanSnapshot.groundAlignment },
          updatedAt: Date.now(),
        };
        saveLocalSession(storedSession);
        writeActivePointer({
          key: jobSessionKey(jobId),
          jobId,
          targetPath,
          viewMode: "editor",
          updatedAt: storedSession.updatedAt,
        });
      } catch (error) {
        toast(error instanceof Error ? error.message : String(error), "error");
      }
    },
    [config, setFile, setToolId, setValue, t, toast]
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

  // Keep the selected workspace type aligned with an explicit tool selection.
  useEffect(() => {
    if (!config) return;
    const types = config.types || [];
    if (!types.length) return;
    if (toolId && config.tools?.[toolId]) {
      const type = types.find((item) => item.tools.includes(toolId));
      if (type && type.id !== activeType) setActiveType(type.id);
      else if (!activeType) setActiveType(types[0].id);
    } else if (!activeType || !types.some((type) => type.id === activeType)) {
      setActiveType(types[0].id);
    }
  }, [config, toolId, activeType, setActiveType]);

  // Pick a sane, dependency-ready default tool once config/readiness arrive.
  useEffect(() => {
    if (!config) return;
    const invalid = !toolId || !config.tools?.[toolId] || !isToolReady(toolId);
    if (!invalid) return;
    const typePool = activeType
      ? selectableToolIds.filter((id) => typeForToolId(id)?.id === activeType)
      : [];
    const first = typePool[0] || selectableToolIds[0];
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
  }, [config, toolId, activeType, selectableToolIds, isToolReady, setToolId, typeForToolId]);

  const hydrateJobFromUrl = useCallback(
    async (jobId: string, routeToolId: string | null) => {
      try {
        const snapshot = await api.getJob(jobId, 0);
        const tool = config?.tools?.[snapshot.tool];
        if (!tool) return;
        if (routeToolId === snapshot.tool && !tool.ui?.client) {
          if (snapshot.tool === "audio.editor") return;
          if (snapshot.tool === "animation.ardy") {
            const active = readActivePointer();
            if (active?.jobId === jobId && readLocalSession(active.key)) {
              return;
            }
          }
          void restoreFormFromJob(jobId, tool);
        }
      } catch {
        /* 404/transient: Viewport resolves the missing-job state */
      }
    },
    [config, restoreFormFromJob]
  );

  // URL -> store: deep links and browser navigation (back/forward).
  useEffect(() => {
    if (!config || loadingConfig) return;
    const currentUrl = `${location.pathname}${location.search}`;
    if (lastWrittenUrlRef.current === currentUrl) {
      lastWrittenUrlRef.current = null;
      return;
    }
    const route = matchPath("/:typeId/:toolId", location.pathname);
    const jobParam = new URLSearchParams(location.search).get("jobid");
    if (!route) {
      if (location.pathname === "/" && jobParam && jobParam !== selectedJobId) {
        setSelectedJobId(jobParam);
        setSelectedAssetKey(null);
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
      }
      return;
    }
    const typeId = decodeParam(route.params.typeId);
    const toolParam = decodeParam(route.params.toolId);
    if (!typeId || !toolParam) return;
    const types = config.types || [];
    const type = types.find((item) => item.id === typeId);
    if (!type) return;
    const readyForType = type.tools.filter((id) => {
      const item = config.tools?.[id];
      return !!item && !item.ui?.hidden && isToolReady(id);
    });
    if (readyForType.length === 0) return;
    const remembered = (lastToolsRef.current || {})[typeId];
    const nextTool = readyForType.includes(toolParam)
      ? toolParam
      : remembered && readyForType.includes(remembered)
        ? remembered
        : readyForType[0];
    const query = jobParam ? new URLSearchParams({ jobid: jobParam }).toString() : "";
    const expectedUrl = `/${encodeURIComponent(typeId)}/${encodeURIComponent(nextTool)}${
      query ? `?${query}` : ""
    }`;
    expectedFromUrlRef.current = { waitingUrl: currentUrl, expectedUrl };
    if (activeType !== typeId) setActiveType(typeId);
    if (toolId !== nextTool) {
      setToolId(nextTool, { preserveSelection: true });
    } else {
      rememberToolForType(typeId, nextTool);
    }
    if (jobParam) {
      if (jobParam !== selectedJobId) {
        setSelectedJobId(jobParam);
        setSelectedAssetKey(null);
        formSeqRef.current += 1;
        setFormJobId(null);
        setFormRestoring(false);
      }
      void hydrateJobFromUrl(jobParam, nextTool);
    } else if (selectedJobId) {
      setSelectedJobId(null);
      setSelectedAssetKey(null);
      formSeqRef.current += 1;
      setFormJobId(null);
      setFormRestoring(false);
    }
    if (expectedUrl !== currentUrl) {
      navigate(expectedUrl, { replace: true });
      lastWrittenUrlRef.current = expectedUrl;
    }
    // Store state refs are intentionally read from the render triggered by
    // location/config changes; adding them would re-run this hydration.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config, loadingConfig, location.key, location.pathname, location.search, navigate]);

  // Store -> URL: type/tool path and selected job query param.
  useEffect(() => {
    if (loadingConfig || !config) return;
    if (!activeType || !toolId) return;
    const type = config.types?.find((item) => item.id === activeType);
    if (!type || !type.tools.includes(toolId) || !config.tools?.[toolId]) return;
    const currentUrl = `${location.pathname}${location.search}`;
    const rootJob =
      location.pathname === "/" ? new URLSearchParams(location.search).get("jobid") : null;
    const params = new URLSearchParams();
    const jobForUrl = selectedJobId || rootJob;
    if (jobForUrl) params.set("jobid", jobForUrl);
    const desiredUrl = `/${encodeURIComponent(activeType)}/${encodeURIComponent(toolId)}${
      params.toString() ? `?${params.toString()}` : ""
    }`;
    const pending = expectedFromUrlRef.current;
    if (pending) {
      if (desiredUrl === pending.expectedUrl && currentUrl === pending.expectedUrl) {
        expectedFromUrlRef.current = null;
      }
      return;
    }
    if (currentUrl === desiredUrl) return;
    const currentRoute = matchPath("/:typeId/:toolId", location.pathname);
    const routeType = decodeParam(currentRoute?.params.typeId);
    const validCurrent = Boolean(
      currentRoute && routeType && (config.types || []).some((item) => item.id === routeType)
    );
    navigate(desiredUrl, { replace: !validCurrent });
    lastWrittenUrlRef.current = desiredUrl;
  }, [
    config,
    loadingConfig,
    activeType,
    toolId,
    selectedJobId,
    location.key,
    location.pathname,
    location.search,
    navigate,
  ]);

  const completeOnboarding = useCallback(() => {
    setOnboarding({ done: true, version: ONBOARDING_VERSION });
    void api
      .updateUiState({ onboarding: { done: true, version: ONBOARDING_VERSION } })
      .catch(() => undefined);
  }, []);

  const replayOnboarding = useCallback(() => {
    setOnboarding((current) => ({ ...current, done: false }));
    void api
      .updateUiState({ onboarding: { done: false } })
      .catch(() => undefined);
  }, []);

  const onboardingOpen =
    !loadingConfig && (!onboarding.done || onboarding.version < ONBOARDING_VERSION);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      config,
      loadingConfig,
      configError,
      toolId,
      setToolId,
      activeType,
      setToolType,
      getValue,
      setValue,
      getFile,
      setFile,
      getFiles,
      setFiles,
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
      openArdyEditorJob,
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
      cancelOperation,
      pauseDependency,
      resumeDependency,
      pauseOperation,
      resumeOperation,
      toolReadiness,
      isToolReady,
      localaiReady,
      settingsOpen,
      settingsTab,
      setSettingsTab,
      openSettings,
      closeSettings,
      toasts,
      toast,
      dismissToast,
      locale,
      setLocale,
      t,
      onboardingOpen,
      completeOnboarding,
      replayOnboarding,
      suggestedLocale,
    }),
    [
      config,
      loadingConfig,
      configError,
      toolId,
      setToolId,
      activeType,
      setToolType,
      getValue,
      setValue,
      getFile,
      setFile,
      getFiles,
      setFiles,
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
      openArdyEditorJob,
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
      cancelOperation,
      pauseDependency,
      resumeDependency,
      pauseOperation,
      resumeOperation,
      toolReadiness,
      isToolReady,
      localaiReady,
      settingsOpen,
      settingsTab,
      setSettingsTab,
      openSettings,
      closeSettings,
      toasts,
      toast,
      dismissToast,
      locale,
      setLocale,
      t,
      onboardingOpen,
      completeOnboarding,
      replayOnboarding,
      suggestedLocale,
    ]
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace(): WorkspaceContextValue {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return context;
}

export function useTool(toolId: string | null) {
  const { config } = useWorkspace();
  return useMemo(() => (toolId && config ? config.tools[toolId] || null : null), [config, toolId]);
}

export { readStorage, writeStorage };
