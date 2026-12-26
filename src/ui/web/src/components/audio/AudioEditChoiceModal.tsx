import { Pencil, RotateCcw, X } from "lucide-react";
import { useAudioEditor } from "../../audio/useAudioEditor";
import { useOpenAudioEditor } from "../../audio/useOpenAudioEditor";
import { useWorkspace } from "../../state/store";

export function AudioEditChoiceModal() {
  const snapshot = useAudioEditor();
  const { continueOriginal, editRendered, cancelChoice } = useOpenAudioEditor();
  const { t } = useWorkspace();
  const choice = snapshot.pendingChoice;
  if (!choice) return null;

  return (
    <div
      className="audio-choice-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) cancelChoice();
      }}
    >
      <div
        className="audio-choice-modal"
        role="dialog"
        aria-modal="true"
        aria-label={t("Edit audio")}
      >
        <header className="audio-choice-head">
          <div>
            <span className="eyebrow">{t("Audio editor")}</span>
            <h2>{t("How do you want to edit this audio?")}</h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            title={t("Close")}
            aria-label={t("Close")}
            onClick={cancelChoice}
          >
            <X size={16} />
          </button>
        </header>
        <p className="hint">
          {t(
            "This audio was rendered by the editor. You can reopen the original edit or start a new edit from this rendered file."
          )}
        </p>
        <div className="audio-choice-actions">
          <button
            type="button"
            className="btn primary"
            onClick={() => void continueOriginal(choice)}
          >
            <RotateCcw size={15} /> {t("Continue original edit")}
          </button>
          <button
            type="button"
            className="btn subtle"
            onClick={() => void editRendered(choice)}
          >
            <Pencil size={15} /> {t("Edit this audio")}
          </button>
        </div>
      </div>
    </div>
  );
}
