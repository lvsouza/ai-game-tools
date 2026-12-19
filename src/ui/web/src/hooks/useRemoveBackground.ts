import { useCallback } from "react";
import { api } from "../api/client";
import { isTerminal, type Artifact, type UploadResult } from "../types";
import { useWorkspace } from "../state/store";

export interface RemoveBackgroundResult {
  upload: UploadResult;
  artifact: Artifact;
}

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

/** Creates a background removal job and returns a cropped copy in uploads. */
export function useRemoveBackground() {
  const { refreshJobs, t } = useWorkspace();

  return useCallback(
    async (original: UploadResult): Promise<RemoveBackgroundResult> => {
      const job = await api.createJob({
        tool: "model3d.background",
        values: { image: original.path },
        advanced: "",
      });
      void refreshJobs();
      let snapshot = job;
      const deadline = Date.now() + 10 * 60 * 1000;
      while (!isTerminal(snapshot.status)) {
        if (Date.now() > deadline) throw new Error(t("timed out removing the background"));
        await sleep(800);
        snapshot = await api.getJob(job.id);
      }
      if (snapshot.status !== "done") {
        throw new Error(snapshot.error || t("failed to remove the background"));
      }
      const artifact =
        snapshot.artifacts.find((item) => item.type === "image") || snapshot.artifacts[0];
      if (!artifact) throw new Error(t("the background job did not generate an image"));
      const response = await fetch(artifact.url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();
      const base = original.name.replace(/\.[^.]+$/, "") || "image";
      const upload = await api.upload(blob, `${base}-no-background.png`);
      void refreshJobs();
      return { upload, artifact };
    },
    [refreshJobs, t]
  );
}
