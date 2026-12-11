import { useWorkspace } from "../state/store";
import { IconCheck, IconAlert, IconInfo, IconX } from "./icons";

/** Bottom-right notifications for completions and errors. */
export function Toasts() {
  const { toasts, dismissToast } = useWorkspace();
  if (toasts.length === 0) return null;
  return (
    <div className="toast-stack" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div key={toast.id} className={`toast ${toast.kind}`}>
          {toast.kind === "ok" ? (
            <IconCheck size={15} />
          ) : toast.kind === "error" ? (
            <IconAlert size={15} />
          ) : (
            <IconInfo size={15} />
          )}
          <span style={{ flex: 1 }}>{toast.message}</span>
          <button type="button" className="icon-btn" onClick={() => dismissToast(toast.id)}>
            <IconX size={13} />
          </button>
        </div>
      ))}
    </div>
  );
}
