import { useWorkspace } from "../state/store";
import { Check, CircleAlert, Info, X } from "lucide-react";

/** Bottom-right notifications for completions and errors. */
export function Toasts() {
  const { toasts, dismissToast } = useWorkspace();
  if (toasts.length === 0) return null;
  return (
    <div className="toast-stack" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div key={toast.id} className={`toast ${toast.kind}`}>
          {toast.kind === "ok" ? (
            <Check size={15} />
          ) : toast.kind === "error" ? (
            <CircleAlert size={15} />
          ) : (
            <Info size={15} />
          )}
          <span style={{ flex: 1 }}>{toast.message}</span>
          <button type="button" className="icon-btn" onClick={() => dismissToast(toast.id)}>
            <X size={13} />
          </button>
        </div>
      ))}
    </div>
  );
}
