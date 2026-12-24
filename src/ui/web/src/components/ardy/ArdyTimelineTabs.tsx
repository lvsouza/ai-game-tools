import { useEffect, useRef, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import { useWorkspace } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import { animationIsBusy } from "../../ardy/timeline";
import { flushArdySession } from "../../ardy/session";
import type { ArdyAnimation } from "../../ardy/types";

function statusLabel(animation: ArdyAnimation, t: (key: string) => string): string {
  if (animation.status === "queued") return t("queued");
  if (animation.status === "generating") return t("generating");
  if (animation.status === "error") return animation.error || t("error");
  if (animation.status === "canceled") return t("canceled");
  if (animation.status === "ready") return t("ready");
  if (animation.dirty) return t("pending");
  return t("draft");
}

export function ArdyTimelineTabs() {
  const snapshot = useArdyStore();
  const { getValue, refreshJobs, toast, t } = useWorkspace();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftName, setDraftName] = useState("");
  const [pendingDelete, setPendingDelete] = useState<ArdyAnimation | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (editingId && inputRef.current) {
      inputRef.current.focus();
      inputRef.current.select();
    }
  }, [editingId]);

  useEffect(() => {
    if (editingId && !snapshot.animations.some((item) => item.id === editingId)) {
      setEditingId(null);
    }
  }, [editingId, snapshot.animations]);

  const beginRename = (animation: ArdyAnimation) => {
    setEditingId(animation.id);
    setDraftName(animation.name);
  };

  const commitRename = () => {
    if (!editingId) return;
    ardyStore.renameAnimation(editingId, draftName);
    setEditingId(null);
  };

  const addTab = () => {
    const duration = Math.max(
      0.5,
      Math.min(
        snapshot.maxPromptSeconds,
        Number(getValue("animation.ardy", "duration")) || 5
      )
    );
    ardyStore.addAnimation(duration);
  };

  const confirmDelete = async () => {
    if (!pendingDelete || deletingId) return;
    const target = pendingDelete;
    setPendingDelete(null);
    setDeletingId(target.id);
    try {
      const state = ardyStore.getSnapshot();
      if (!state.editorJobId) {
        const duration = Math.max(
          0.5,
          Math.min(
            state.maxPromptSeconds,
            Number(getValue("animation.ardy", "duration")) || 5
          )
        );
        const wasLast = state.animations.length <= 1;
        ardyStore.removeAnimation(target.id, duration);
        flushArdySession();
        toast(
          wasLast
            ? t("Animation deleted. A new empty tab was created.")
            : t("Animation and its assets were deleted."),
          "ok"
        );
        return;
      }
      await api.deleteArdyAnimation(state.editorJobId, target.id);
      const duration = Math.max(
        0.5,
        Math.min(
          state.maxPromptSeconds,
          Number(getValue("animation.ardy", "duration")) || 5
        )
      );
      const wasLast = state.animations.length <= 1;
      ardyStore.removeAnimation(target.id, duration);
      ardyStore.setFinalExportReady(false);
      flushArdySession();
      void refreshJobs();
      toast(
        wasLast
          ? t("Animation deleted. A new empty tab was created.")
          : t("Animation and its assets were deleted."),
        "ok"
      );
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    } finally {
      setDeletingId(null);
    }
  };

  const isLastTab = snapshot.animations.length <= 1;

  return (
    <>
    <div className="ardy-tabs" role="tablist" aria-label={t("Animations")}>
      <button
        type="button"
        className="ardy-tab-add"
        onClick={addTab}
        title={t("Add animation")}
        aria-label={t("Add animation")}
      >
        <Plus size={14} />
      </button>
      {snapshot.animations.map((animation) => {
        const active = animation.id === snapshot.activeAnimationId;
        const busy = animationIsBusy(animation) || deletingId === animation.id;
        const editing = editingId === animation.id;
        return (
          <div
            key={animation.id}
            className={`ardy-tab${active ? " active" : ""}${
              editing ? " editing" : ""
            }`}
            role="tab"
            aria-selected={active}
            onClick={() => {
              if (!editing) ardyStore.selectAnimation(animation.id);
            }}
            onDoubleClick={(event) => {
              event.stopPropagation();
              beginRename(animation);
            }}
            title={`${animation.name} · ${statusLabel(animation, t)}`}
          >
            <span className={`ardy-tab-dot status-${animation.status}`} aria-hidden="true" />
            {editing ? (
              <input
                ref={inputRef}
                className="ardy-tab-input"
                value={draftName}
                onChange={(event) => setDraftName(event.target.value)}
                onClick={(event) => event.stopPropagation()}
                onDoubleClick={(event) => event.stopPropagation()}
                onBlur={commitRename}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    commitRename();
                  } else if (event.key === "Escape") {
                    event.preventDefault();
                    setEditingId(null);
                  }
                }}
              />
            ) : (
              <span className="ardy-tab-name">{animation.name}</span>
            )}
            <button
              type="button"
              className="ardy-tab-close"
              disabled={busy}
              title={t("Delete animation")}
              aria-label={t("Delete animation")}
              onClick={(event) => {
                event.stopPropagation();
                setPendingDelete(animation);
              }}
            >
              <Trash2 size={12} />
            </button>
          </div>
        );
      })}
    </div>
    {pendingDelete && (
      <div
        className="ardy-modal-backdrop"
        role="presentation"
        onClick={(event) => {
          if (event.target === event.currentTarget) setPendingDelete(null);
        }}
      >
        <div
          className="ardy-modal"
          role="dialog"
          aria-modal="true"
          aria-label={t("Delete animation")}
        >
          <h3>{t("Delete animation?")}</h3>
          <p>
            {t(
              "This permanently removes \"{name}\" and all of its generated assets. It cannot be undone.",
              { name: pendingDelete.name }
            )}
          </p>
          <p>{t("The final exported GLB becomes outdated and is removed as well.")}</p>
          {isLastTab && (
            <p>
              {t(
                "The target model and editor job are kept; a new empty animation tab will be created automatically."
              )}
            </p>
          )}
          <div className="ardy-modal-actions">
            <button
              type="button"
              className="btn subtle small"
              onClick={() => setPendingDelete(null)}
            >
              {t("Cancel")}
            </button>
            <button
              type="button"
              className="btn primary small danger"
              onClick={() => void confirmDelete()}
              disabled={Boolean(deletingId)}
            >
              <Trash2 size={13} /> {t("Delete")}
            </button>
          </div>
        </div>
      </div>
    )}
    </>
  );
}
