import { useEffect, useRef, useState } from "react";
import { useWorkspace } from "../../state/store";
import type { JobPreview, JobSnapshot } from "../../types";
import { ElapsedTime } from "../ElapsedTime";
import { ImageStage } from "../ImageViewer";
import { JobProgressBar } from "../JobProgressBar";
import type { LoadingInputs } from "./LoadingStage";

const useLivePreviewUrl = (preview?: JobPreview | null): string | null => {
  const [displayUrl, setDisplayUrl] = useState<string | null>(null);
  const currentUrlRef = useRef<string | null>(null);

  useEffect(() => {
    const base = preview?.url;
    if (!base) return;
    const version = preview?.version || "";
    const separator = base.includes("?") ? "&" : "?";
    const target = `${base}${separator}v=${encodeURIComponent(version)}`;
    let cancelled = false;
    const controller = new AbortController();

    fetch(target, { cache: "no-store", signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.blob();
      })
      .then((blob) => {
        if (cancelled) return;
        const next = URL.createObjectURL(blob);
        const previous = currentUrlRef.current;
        currentUrlRef.current = next;
        setDisplayUrl(next);
        if (previous) URL.revokeObjectURL(previous);
      })
      .catch(() => {
        /* keep the previous frame until the next valid one arrives */
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [preview?.url, preview?.version]);

  useEffect(
    () => () => {
      const current = currentUrlRef.current;
      if (current) URL.revokeObjectURL(current);
      currentUrlRef.current = null;
    },
    []
  );

  return displayUrl;
};

interface LiveImagePreviewProps {
  job: JobSnapshot;
  inputs?: LoadingInputs;
}

export function LiveImagePreview({ job, inputs }: LiveImagePreviewProps) {
  const { t } = useWorkspace();
  const previewUrl = useLivePreviewUrl(job.preview);
  const fallbackUrl = job.tool === "image.edit" ? inputs?.imageUrl : undefined;
  const imageUrl = previewUrl || fallbackUrl || null;
  const queued = job.status === "queued";

  return (
    <div className="canvas-workbench live-preview-workbench">
      <div className="canvas-stage-shell">
        <div className="viewport-stage">
          <ImageStage url={imageUrl} alt={job.title || t("Preview")} live>
            <div className="live-preview-skeleton" aria-hidden="true" />
            <div className="live-preview-status" role="status" aria-live="polite">
              <span className="live-preview-label">
                <span className="spinner" />
                {queued ? t("Waiting in queue") : t("Generating…")}
              </span>
              {job.progress && <JobProgressBar progress={job.progress} compact />}
              {job.started && <ElapsedTime started={job.started} />}
            </div>
          </ImageStage>
        </div>
      </div>
    </div>
  );
}
