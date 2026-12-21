import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { DependenciesStatus } from "../types";

export interface DependencyActions {
  status: DependenciesStatus | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  install: (
    id: string,
    opts?: { parts?: string | string[]; token?: string }
  ) => Promise<DependenciesStatus>;
  remove: (id: string, parts?: string | string[]) => Promise<DependenciesStatus>;
  cancel: (id: string) => Promise<DependenciesStatus>;
  pause: (id: string) => Promise<DependenciesStatus>;
  resume: (id: string) => Promise<DependenciesStatus>;
  cancelOperation: (opId: string) => Promise<DependenciesStatus>;
  pauseOperation: (opId: string) => Promise<DependenciesStatus>;
  resumeOperation: (opId: string) => Promise<DependenciesStatus>;
}

export function useDependencies(enabled: boolean): DependencyActions {
  const [status, setStatus] = useState<DependenciesStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listDependencies();
      setStatus(data);
      setError(null);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const tick = async () => {
      try {
        const data = await api.listDependencies();
        if (!alive) return;
        setStatus(data);
        setError(null);
      } catch (exc) {
        if (!alive) return;
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    };
    void tick();
    const timer = window.setInterval(tick, 2000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [enabled]);

  const install = useCallback(
    async (
      id: string,
      opts: { parts?: string | string[]; token?: string } = {}
    ) => {
      const data = await api.installDependency(id, opts);
      setStatus(data);
      setError(null);
      return data;
    },
    []
  );

  const remove = useCallback(async (id: string, parts: string | string[] = "all") => {
    const data = await api.removeDependency(id, parts);
    setStatus(data);
    setError(null);
    return data;
  }, []);

  const cancel = useCallback(async (id: string) => {
    const data = await api.cancelDependency(id);
    setStatus(data);
    setError(null);
    return data;
  }, []);

  const pause = useCallback(async (id: string) => {
    const data = await api.pauseDependency(id);
    setStatus(data);
    setError(null);
    return data;
  }, []);

  const resume = useCallback(async (id: string) => {
    const data = await api.resumeDependency(id);
    setStatus(data);
    setError(null);
    return data;
  }, []);

  const cancelOperation = useCallback(async (opId: string) => {
    const data = await api.cancelOperation(opId);
    setStatus(data);
    setError(null);
    return data;
  }, []);

  const pauseOperation = useCallback(async (opId: string) => {
    const data = await api.pauseOperation(opId);
    setStatus(data);
    setError(null);
    return data;
  }, []);

  const resumeOperation = useCallback(async (opId: string) => {
    const data = await api.resumeOperation(opId);
    setStatus(data);
    setError(null);
    return data;
  }, []);

  return {
    status,
    loading,
    error,
    refresh,
    install,
    remove,
    cancel,
    pause,
    resume,
    cancelOperation,
    pauseOperation,
    resumeOperation,
  };
}
