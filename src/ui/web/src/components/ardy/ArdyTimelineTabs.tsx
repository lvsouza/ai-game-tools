import { useEffect, useRef, useState } from "react";
import { Plus, X } from "lucide-react";
import { useWorkspace } from "../../state/store";
import { ardyStore } from "../../ardy/ardyStore";
import { useArdyStore } from "../../ardy/useArdy";
import { animationIsBusy } from "../../ardy/timeline";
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
  const { getValue, t } = useWorkspace();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftName, setDraftName] = useState("");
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
      Math.min(10, Number(getValue("animation.ardy", "duration")) || 5)
    );
    ardyStore.addAnimation(duration);
  };

  return (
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
        const busy = animationIsBusy(animation);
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
            {snapshot.animations.length > 1 && (
              <button
                type="button"
                className="ardy-tab-close"
                disabled={busy}
                title={t("Remove animation")}
                aria-label={t("Remove animation")}
                onClick={(event) => {
                  event.stopPropagation();
                  ardyStore.removeAnimation(animation.id);
                }}
              >
                <X size={11} />
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
