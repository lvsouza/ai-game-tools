import { statusLabel } from "../tools/shared";

export function JobStatusBadge({ status, queuePosition }: { status: string; queuePosition?: number }) {
  return (
    <span className={`status-badge ${status}`}>
      {statusLabel({ status, queue_position: queuePosition })}
    </span>
  );
}
