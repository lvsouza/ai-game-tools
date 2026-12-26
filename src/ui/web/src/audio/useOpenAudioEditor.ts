import { useCallback } from "react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import { jobIdFromArtifactUrl } from "../utils/assetDrag";
import type { Artifact, JobSnapshot, UploadResult } from "../types";
import { audioEditorStore } from "./audioEditorStore";
import {
  defaultAudioEdits,
  editsFromJobValues,
  type AudioEditChoice,
  type AudioEditState,
  type AudioEditorSource,
} from "./types";

const TARGET_TOOL = "audio.editor";
const TARGET_FIELD = "audio";

function cleanName(raw: string | undefined, fallback: string): string {
  const base = raw || fallback;
  return base.replace(/^[0-9a-f]{32}-/i, "") || fallback;
}

export function useOpenAudioEditor() {
  const { setToolId, setFile, selectJob, toast, t } = useWorkspace();

  const applySource = useCallback(
    (
      upload: UploadResult,
      blobUrl: string,
      fallbackName: string,
      edits: AudioEditState,
      extra?: { jobId?: string; artifactName?: string }
    ) => {
      const name = cleanName(upload.name, fallbackName);
      setFile(TARGET_TOOL, TARGET_FIELD, {
        path: upload.path,
        name,
        size: upload.size,
        blobUrl,
        analysis: upload.analysis,
      });
      setToolId(TARGET_TOOL);
      selectJob(null);
      const source: AudioEditorSource = {
        path: upload.path,
        name,
        size: upload.size,
        url: blobUrl,
        jobId: extra?.jobId,
        artifactName: extra?.artifactName,
      };
      audioEditorStore.openEditor(source, edits);
    },
    [selectJob, setFile, setToolId]
  );

  const attachArtifactAndOpen = useCallback(
    async (
      artifact: Artifact,
      jobId: string | null,
      edits: AudioEditState = defaultAudioEdits()
    ) => {
      let upload: UploadResult;
      let blobUrl: string;
      if (jobId) {
        upload = await api.attachAsset({
          job_id: jobId,
          artifact: artifact.name,
          target_tool: TARGET_TOOL,
          target_field: TARGET_FIELD,
        });
        blobUrl = artifact.url;
      } else {
        const response = await fetch(artifact.url);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const blob = await response.blob();
        upload = await api.upload(blob, artifact.name, {
          toolId: TARGET_TOOL,
          fieldName: TARGET_FIELD,
        });
        blobUrl = URL.createObjectURL(blob);
      }
      applySource(upload, blobUrl, artifact.name, edits, {
        jobId: jobId || undefined,
        artifactName: artifact.name,
      });
    },
    [applySource]
  );

  const openArtifact = useCallback(
    async (artifact: Artifact, sourceJob?: JobSnapshot | null) => {
      try {
        const jobId = sourceJob?.id || jobIdFromArtifactUrl(artifact.url);
        let job: JobSnapshot | null = sourceJob || null;
        if (jobId && !job) {
          job = await api.getJob(jobId).catch(() => null);
        }
        if (job && job.tool === TARGET_TOOL) {
          audioEditorStore.setPendingChoice({
            artifact,
            jobId: job.id,
            job,
          });
          return;
        }
        await attachArtifactAndOpen(artifact, jobId);
        toast(t("Audio attached to the editor."), "ok");
      } catch (error) {
        toast(
          t("Failed to open the audio in the editor: {error}", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      }
    },
    [attachArtifactAndOpen, t, toast]
  );

  const continueOriginal = useCallback(
    async (choice: AudioEditChoice) => {
      try {
        const upload = await api.attachAsset({
          job_id: choice.jobId,
          field: TARGET_FIELD,
          target_tool: TARGET_TOOL,
          target_field: TARGET_FIELD,
        });
        const blobUrl = `/api/jobs/${encodeURIComponent(choice.jobId)}/inputs/${TARGET_FIELD}`;
        const edits = editsFromJobValues(choice.job.values);
        applySource(upload, blobUrl, "audio", edits, { jobId: choice.jobId });
        audioEditorStore.setPendingChoice(null);
        toast(t("Original edit restored."), "ok");
      } catch (error) {
        toast(
          t("Failed to restore the original edit: {error}", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      }
    },
    [applySource, t, toast]
  );

  const editRendered = useCallback(
    async (choice: AudioEditChoice) => {
      audioEditorStore.setPendingChoice(null);
      try {
        await attachArtifactAndOpen(choice.artifact, choice.jobId, defaultAudioEdits());
        toast(t("Audio attached to the editor."), "ok");
      } catch (error) {
        toast(
          t("Failed to open the audio in the editor: {error}", {
            error: error instanceof Error ? error.message : String(error),
          }),
          "error"
        );
      }
    },
    [attachArtifactAndOpen, t, toast]
  );

  const cancelChoice = useCallback(() => {
    audioEditorStore.setPendingChoice(null);
  }, []);

  return {
    openArtifact,
    continueOriginal,
    editRendered,
    cancelChoice,
  };
}
