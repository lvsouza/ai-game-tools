import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import { isTerminal, type JobSnapshot } from "../types";
import { useWorkspace } from "../state/store";

/**
 * Polls the snapshot of one job (incremental log via ?since=) until it reaches
 * a terminal state. Emits a toast when the job finishes (deduplicated —
 * multiple consumers of the same job trigger a single notice).
 */
const announced = new Set<string>();

export function useJobDetail(jobId: string | null): {
  job: JobSnapshot | null;
  missing: boolean;
} {
  const { toast, t } = useWorkspace();
  const [job, setJob] = useState<JobSnapshot | null>(null);
  const [missing, setMissing] = useState(false);
  const sinceRef = useRef(0);
  const prevStatusRef = useRef<string | null>(null);

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      setMissing(false);
      return;
    }
    sinceRef.current = 0;
    prevStatusRef.current = null;
    setJob(null);
    setMissing(false);

    let alive = true;
    let timer: number | undefined;
    let stopped = false;

    const poll = async () => {
      try {
        const snapshot = await api.getJob(jobId, sinceRef.current);
        if (!alive || stopped) return;
        setJob((current) => {
          const log = snapshot.log && snapshot.log.length
            ? [...(current?.log || []), ...snapshot.log]
            : current?.log || [];
          return { ...snapshot, log };
        });
        sinceRef.current = snapshot.log_version ?? sinceRef.current;
        const status = snapshot.status;
        if (isTerminal(status) && prevStatusRef.current && prevStatusRef.current !== status) {
          const key = `${jobId}:${status}`;
          if (!announced.has(key)) {
            announced.add(key);
            if (status === "done") toast(t("Generation completed."), "ok");
            else if (status === "error") toast(t("Generation failed."), "error");
            else if (status === "canceled") toast(t("Job canceled."), "info");
          }
          stopped = true;
          return;
        }
        prevStatusRef.current = status;
        if (!isTerminal(status)) {
          timer = window.setTimeout(poll, status === "queued" ? 1000 : 500);
        }
      } catch (error) {
        if (!alive || stopped) return;
        if (error instanceof ApiError && error.status === 404) {
          setMissing(true);
          setJob(null);
          stopped = true;
          return;
        }
        timer = window.setTimeout(poll, 2000);
      }
    };
    poll();

    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [jobId, toast, t]);

  return { job, missing };
}
