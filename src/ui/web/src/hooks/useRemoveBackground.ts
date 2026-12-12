import { useCallback } from "react";
import { api } from "../api/client";
import { isTerminal, type Artifact, type UploadResult } from "../types";
import { useWorkspace } from "../state/store";

export interface RemoveBackgroundResult {
  upload: UploadResult;
  artifact: Artifact;
}

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

/** Cria um job de remoção de fundo e devolve uma cópia recortada em uploads. */
export function useRemoveBackground() {
  const { refreshJobs } = useWorkspace();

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
        if (Date.now() > deadline) throw new Error("tempo esgotado removendo o fundo");
        await sleep(800);
        snapshot = await api.getJob(job.id);
      }
      if (snapshot.status !== "done") {
        throw new Error(snapshot.error || "falha ao remover o fundo");
      }
      const artifact =
        snapshot.artifacts.find((item) => item.type === "image") || snapshot.artifacts[0];
      if (!artifact) throw new Error("o job de fundo não gerou uma imagem");
      const response = await fetch(artifact.url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();
      const base = original.name.replace(/\.[^.]+$/, "") || "imagem";
      const upload = await api.upload(blob, `${base}-sem-fundo.png`);
      void refreshJobs();
      return { upload, artifact };
    },
    [refreshJobs]
  );
}
