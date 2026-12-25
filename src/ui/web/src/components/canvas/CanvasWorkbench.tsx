import { useEffect, useMemo, useState, type ReactNode } from "react";
import { formatSize } from "../../api/client";
import { useWorkspace } from "../../state/store";
import { assetName, canvasArtifacts, isJsonArtifact } from "../../tools/shared";
import type { Artifact, JobSnapshot } from "../../types";
import { CompareSlider } from "../CompareSlider";
import { ImageArtifact } from "../ImageViewer";
import { LazyModel3DViewer } from "../Model3DViewerLazy";
import { WaveformPlayer } from "../WaveformPlayer";
import { Download, File } from "lucide-react";
import { SceneToolbar, SceneToolButton, SceneToolGroup } from "../SceneToolbar";
import { ArtifactGallery } from "./ArtifactGallery";
import { JsonArtifactView } from "../JsonViewer";
import { getCompareCandidate } from "./jobContext";

interface CanvasWorkbenchProps {
  job: JobSnapshot;
  artifact: Artifact | null;
}

export function CanvasWorkbench({ job, artifact }: CanvasWorkbenchProps) {
  const { selectJob, getFile, config, jobs, t } = useWorkspace();
  const artifacts = useMemo(() => canvasArtifacts(job), [job]);
  const selected = artifact || artifacts.find((item) => item.primary) || artifacts[0] || null;
  const [compareOn, setCompareOn] = useState(false);

  useEffect(() => {
    setCompareOn(false);
  }, [job.id]);

  const compareCandidate = useMemo(
    () => getCompareCandidate(job, selected, config, jobs, getFile),
    [job, selected, config, jobs, getFile]
  );

  useEffect(() => {
    if (!compareCandidate && compareOn) setCompareOn(false);
  }, [compareCandidate, compareOn]);

  if (!selected) {
    return (
      <div className="viewport-body">
        <p className="hint">{t("No artifacts available for this job.")}</p>
      </div>
    );
  }

  const selectAsset = (next: Artifact) =>
    selectJob(job.id, { switchTool: false, assetKey: `${job.id}:${next.url}` });

  const multiple = artifacts.length > 1;
  const canCompare = Boolean(compareCandidate && selected.type === "image");
  const viewControls = canCompare ? (
    <SceneToolGroup label={t("Compare")}>
      <SceneToolButton
        title={t("Compare original and result")}
        text="A/B"
        active={compareOn}
        onClick={() => setCompareOn((value) => !value)}
      >
        <span className="scene-tool-dot" />
      </SceneToolButton>
    </SceneToolGroup>
  ) : null;

  let stage: ReactNode;
  if (selected.type === "image") {
    stage = (
      <div className="viewport-stage">
        {compareOn && compareCandidate ? (
          <CompareSlider
            beforeUrl={compareCandidate.url}
            afterUrl={selected.url}
            beforeLabel={compareCandidate.name}
            afterLabel={assetName(selected)}
          />
        ) : (
          <ImageArtifact artifact={selected} />
        )}
      </div>
    );
  } else if (selected.type === "audio") {
    stage = (
      <div className="viewport-stage">
        <div className="viewport-audio">
          <WaveformPlayer artifact={selected} />
        </div>
      </div>
    );
  } else if (selected.type === "model") {
    stage = (
      <div className="viewport-stage">
        <LazyModel3DViewer
          url={selected.url}
          name={assetName(selected)}
          clipName={
            selected.internal ? selected.animation_name || undefined : undefined
          }
          compareUrl={compareCandidate?.url}
          compareName={compareCandidate?.name}
        />
      </div>
    );
  } else if (isJsonArtifact(selected)) {
    stage = (
      <div className="viewport-stage">
        <JsonArtifactView artifact={selected} />
      </div>
    );
  } else {
    stage = (
      <div className="viewport-stage">
        <div className="artifact-file-preview">
          <span className="afp-icon">
            <File size={34} />
          </span>
          <div className="afp-info">
            <strong>{assetName(selected)}</strong>
            <span>
              {selected.mime || selected.type} · {formatSize(selected.size)}
            </span>
          </div>
          <a className="btn subtle small" href={`${selected.url}?download=1`} download>
            <Download size={14} /> {t("Download")}
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="canvas-workbench">
      <div className={`canvas-stage-shell${selected.type === "model" ? " is-3d" : ""}`}>
        {selected.type !== "model" && viewControls && (
          <SceneToolbar className="canvas-stage-toolbar">{viewControls}</SceneToolbar>
        )}
        {stage}
      </div>
      {multiple && (
        <div className="canvas-dock">
          <ArtifactGallery
            artifacts={artifacts}
            selectedUrl={selected.url}
            job={job}
            onSelect={selectAsset}
          />
        </div>
      )}
    </div>
  );
}
