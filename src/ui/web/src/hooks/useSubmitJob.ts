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
  const { getValue, getFile, getFiles, getRandomSeed, setValue, selectJob, refreshJobs, toast, t } =
    useWorkspace();

  return useCallback(async () => {
    if (!tool) return false;
    const { values, missing } = collectValues(
      tool,
      (f) => getValue(tool.id, f),
      (f) => getFile(tool.id, f),
      (f) => getFiles(tool.id, f)
    );
    if (missing.length > 0) {
      toast(t("Fill in the required fields: {fields}", { fields: missing.join(", ") }), "error");
      return false;
    }

    let usedSeed: number | null = null;
    if (getRandomSeed(tool.id)) {
      const seedField = (tool.fields || []).find(
        (field) => field.name === "seed" || field.name.endsWith("_seed")
      );
      if (seedField) {
        usedSeed = Math.floor(Math.random() * 2_147_483_647);
        values[seedField.name] = usedSeed;
        setValue(tool.id, seedField.name, usedSeed);
      }
    }

    try {
      const job = await api.createJob({
        tool: tool.id,
        values,
        advanced: "",
      });
      selectJob(job.id, { preserveForm: true });
      toast(
        usedSeed === null
          ? t("Job submitted to the queue.")
          : t("Job submitted to the queue (seed {seed}).", { seed: usedSeed }),
        "ok"
      );
      void refreshJobs();
      return true;
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
      return false;
    }
  }, [tool, getValue, getFile, getFiles, getRandomSeed, setValue, selectJob, refreshJobs, toast, t]);
}
