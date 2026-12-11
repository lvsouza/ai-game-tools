import { useCallback } from "react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import { collectValues } from "../tools/shared";
import type { ToolConfig } from "../types";

/**
 * Shared job submission flow: collects form state, validates required fields,
 * posts the job and selects it so the result panel follows it live.
 */
export function useSubmitJob(tool: ToolConfig | null) {
  const { getValue, getFile, getAdvanced, selectJob, refreshJobs, toast } = useWorkspace();

  return useCallback(async () => {
    if (!tool) return false;
    const { values, missing } = collectValues(tool, (f) => getValue(tool.id, f), (f) =>
      getFile(tool.id, f)
    );
    if (missing.length > 0) {
      toast(`Preencha os campos obrigatórios: ${missing.join(", ")}`, "error");
      return false;
    }
    try {
      const job = await api.createJob({
        tool: tool.id,
        values,
        advanced: getAdvanced(tool.id),
      });
      selectJob(job.id);
      toast("Job enviado para a fila.", "ok");
      void refreshJobs();
      return true;
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
      return false;
    }
  }, [tool, getValue, getFile, getAdvanced, selectJob, refreshJobs, toast]);
}
