import { useState } from "react";
import { Eraser, LoaderCircle, Scissors, Sparkles } from "lucide-react";
import { api } from "../../api/client";
import { audioEditorStore } from "../../audio/audioEditorStore";
import { editedDuration } from "../../audio/audioPreview";
import { defaultAudioEdits, serializeCuts } from "../../audio/types";
import { useAudioEditor } from "../../audio/useAudioEditor";
import { useWorkspace, useTool } from "../../state/store";

export function AudioEditorFooterBar() {
  const tool = useTool("audio.editor");
  const snapshot = useAudioEditor();
  const {
    getFile,
    selectJob,
    refreshJobs,
    clearToolForm,
    formRestoring,
    toast,
    t,
  } = useWorkspace();
  const [sending, setSending] = useState(false);

  if (!tool) return null;
  const meta = getFile(tool.id, "audio");
  const hasSource = Boolean(meta?.path && meta?.blobUrl);
  const editorVisible = Boolean(
    snapshot.open && snapshot.source && snapshot.source.path === meta?.path
  );
  const edits = snapshot.edits;
  const keptDuration =
    snapshot.duration > 0 ? editedDuration(edits, snapshot.duration) : 0;
  const emptySelection = snapshot.duration > 0 && keptDuration <= 0.001;
  const busy = sending || snapshot.submitting;

  const openEditor = () => {
    if (!meta?.path || !meta.blobUrl) return;
    selectJob(null);
    audioEditorStore.openEditor(
      {
        path: meta.path,
        name: meta.name,
        size: meta.size,
        url: meta.blobUrl,
      },
      defaultAudioEdits()
    );
  };

  const render = async () => {
    if (!snapshot.source || busy || emptySelection) return;
    setSending(true);
    audioEditorStore.setSubmitting(true);
    try {
      const values = {
        audio: snapshot.source.path,
        trim_start: edits.trimStart,
        trim_end: edits.trimEnd,
        cuts: serializeCuts(edits.cuts),
        gain_db: edits.gainDb,
        eq_low_db: edits.eqLowDb,
        eq_mid_db: edits.eqMidDb,
        eq_high_db: edits.eqHighDb,
        normalize: edits.normalize,
        format: edits.format,
      };
      const job = await api.createJob({
        tool: "audio.editor",
        values,
        advanced: "",
      });
      audioEditorStore.closeEditor();
      selectJob(job.id);
      toast(t("Render job submitted to the queue."), "ok");
      void refreshJobs();
    } catch (error) {
      toast(
        t("Failed to submit the render: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    } finally {
      setSending(false);
      audioEditorStore.setSubmitting(false);
    }
  };

  if (editorVisible) {
    return (
      <div className="generate-bar audio-editor-footer">
        <div className="audio-editor-footer-actions">
          <button
            type="button"
            className="btn primary generate-btn"
            onClick={() => void render()}
            disabled={busy || emptySelection}
            title={
              emptySelection
                ? t("Keep at least a small part of the audio to render.")
                : t("Render the edited audio in the job queue")
            }
          >
            {busy ? (
              <>
                <LoaderCircle size={17} className="spinner" /> {t("Sending…")}
              </>
            ) : (
              <>
                <Sparkles size={17} /> {t("Render")}
              </>
            )}
          </button>
          <button
            type="button"
            className="btn subtle generate-clear"
            onClick={() => audioEditorStore.closeEditor()}
            disabled={busy}
            title={t("Close the editor without rendering")}
          >
            <Scissors size={15} /> {t("Close")}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="generate-bar">
      <button
        type="button"
        className="btn primary generate-btn"
        onClick={openEditor}
        disabled={!hasSource || formRestoring}
        title={
          hasSource
            ? t("Open the audio editor")
            : t("Upload an audio file first")
        }
      >
        <Sparkles size={17} /> {t("Open editor")}
      </button>
      <button
        type="button"
        className="btn subtle generate-clear"
        onClick={() => clearToolForm(tool.id)}
        disabled={formRestoring}
        title={t("Clear form fields")}
      >
        <Eraser size={15} /> {t("Clear")}
      </button>
    </div>
  );
}
