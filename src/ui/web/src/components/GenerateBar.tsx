import { useState } from "react";
import { api } from "../api/client";
import { IconSparkles, IconLoader } from "./icons";
import { useWorkspace, useTool } from "../state/store";
import { useSubmitJob } from "../hooks/useSubmitJob";
import { isTerminal } from "../types";

interface GenerateBarProps {
  toolId: string;
  busy?: boolean;
}

/** Prominent generation button + contextual cancel for the selected job. */
export function GenerateBar({ toolId }: GenerateBarProps) {
  const tool = useTool(toolId);
  const { selectedJobId, jobs } = useWorkspace();
  const submit = useSubmitJob(tool);
  const [sending, setSending] = useState(false);

  if (!tool) return null;

  const selectedJob = selectedJobId ? jobs.find((item) => item.id === selectedJobId) : null;
  const selectedIsActive = !!selectedJob && !isTerminal(selectedJob.status);

  const handleClick = async () => {
    setSending(true);
    try {
      await submit();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="generate-bar">
      <button
        type="button"
        className="btn primary generate-btn"
        onClick={handleClick}
        disabled={sending}
      >
        {sending ? (
          <>
            <IconLoader size={17} className="spinner" /> Enviando…
          </>
        ) : (
          <>
            <IconSparkles size={17} /> Gerar
          </>
        )}
      </button>
      {selectedIsActive && <CancelButton jobId={selectedJob!.id} />}
    </div>
  );
}

interface CancelButtonProps {
  jobId: string;
}

export function CancelButton({ jobId }: CancelButtonProps) {
  const { jobs, refreshJobs, toast } = useWorkspace();
  const job = jobs.find((item) => item.id === jobId);
  const active = !!job && !isTerminal(job.status);

  return (
    <button
      type="button"
      className="btn subtle"
      onClick={handleCancel}
      disabled={!active}
      title={active ? "Cancelar job" : "Job já finalizado"}
    >
      Cancelar
    </button>
  );

  async function handleCancel() {
    try {
      await api.cancelJob(jobId);
      toast("Cancelamento solicitado.", "info");
      void refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  }
}
