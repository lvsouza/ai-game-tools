import { Check, Info } from "lucide-react";
import { formatSize } from "../../api/client";
import { useWorkspace } from "../../state/store";

interface ReadyStepProps {
  installedCount: number;
  activeCount: number;
  diskFree?: number | null;
}

/** Last slide: summary and the way into the workspace. */
export function ReadyStep({ installedCount, activeCount, diskFree }: ReadyStepProps) {
  const { t } = useWorkspace();
  return (
    <div className="onboarding-slide ready-step">
      <div className="ready-mark" aria-hidden="true">
        <Check size={30} />
      </div>
      <h1 className="onboarding-title">{t("You're all set")}</h1>
      <p className="onboarding-lead">
        {t(
          "Your studio is ready. Downloads keep running in the background while you explore."
        )}
      </p>

      <div className="ready-stats">
        <div className="ready-stat">
          <b>{installedCount}</b>
          <span>{t("tools installed")}</span>
        </div>
        <div className="ready-stat">
          <b>{activeCount}</b>
          <span>{t("downloads in progress")}</span>
        </div>
        {diskFree != null && (
          <div className="ready-stat">
            <b>{formatSize(diskFree)}</b>
            <span>{t("free on disk")}</span>
          </div>
        )}
      </div>

      <p className="ready-tip">
        <Info size={14} />
        {t("Tip: downloads also appear in the queue at the top right.")}
      </p>
    </div>
  );
}
