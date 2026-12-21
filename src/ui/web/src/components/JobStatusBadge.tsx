import { statusLabel } from "../tools/shared";
import { ElapsedTime } from "./ElapsedTime";

export function JobStatusBadge({
  status,
  queuePosition,
  started,
}: {
  status: string;
  queuePosition?: number;
  started?: string | null;
}) {
  return (
    <span className={`status-badge ${status}`}>
      {statusLabel({ status, queue_position: queuePosition })}
      {status === "running" && started && <ElapsedTime started={started} />}
    </span>
  );
}
