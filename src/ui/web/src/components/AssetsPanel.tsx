import { useMemo, useState } from "react";
import { useWorkspace, useTool } from "../state/store";
import { ArtifactThumb } from "./AssetThumb";
import {
  artifactsForAssetFilter,
  jobTitle,
  statusLabel,
  type AssetFilter,
} from "../tools/shared";
import { IconFile } from "./icons";
import type { Artifact, JobSummary } from "../types";

const FILTERS: { value: AssetFilter; label: string }[] = [
  { value: "", label: "Todos" },
  { value: "image", label: "Imagens" },
  { value: "audio", label: "Áudio" },
  { value: "model", label: "3D" },
  { value: "file", label: "Arquivos" },
];

/** Painel direito: biblioteca de assets (grade). */
export function AssetsPanel() {
  return (
    <aside className="assets-panel">
      <AssetsGrid />
    </aside>
  );
}

interface AssetItem {
  job: JobSummary;
  artifact: Artifact | null;
  key: string;
}

/** Uma entrada por artifact visível; jobs sem mídia/artefato viram placeholder. */
function buildEntries(jobs: JobSummary[], filter: AssetFilter): AssetItem[] {
  const entries: AssetItem[] = [];
  for (const job of jobs) {
    if (job.status === "running" || job.status === "queued") {
      if (filter === "") entries.push({ job, artifact: null, key: job.id });
      continue;
    }
    const artifacts = artifactsForAssetFilter(job, filter);
    for (const artifact of artifacts) {
      entries.push({ job, artifact, key: `${job.id}:${artifact.url}` });
    }
    if (artifacts.length === 0 && filter === "") {
      entries.push({ job, artifact: null, key: job.id });
    }
  }
  return entries;
}

function AssetsGrid() {
  const { jobs, selectJob } = useWorkspace();
  const [filter, setFilter] = useState<AssetFilter>("");
  const entries = useMemo(() => buildEntries(jobs, filter), [jobs, filter]);

  return (
    <>
      <div className="assets-filter">
        {FILTERS.map((option) => (
          <button
            key={option.value}
            type="button"
            className={`chip${filter === option.value ? " active" : ""}`}
            onClick={() => setFilter(option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>
      <div className="assets-grid">
        {entries.length === 0 && (
          <div className="assets-empty">
            <IconFile size={22} />
            <p>Nenhum asset ainda. Gere algo e aparece aqui.</p>
          </div>
        )}
        {entries.map((entry) => (
          <AssetCard
            key={entry.key}
            entry={entry}
            onSelect={() => {
              selectJob(entry.job.id, {
                switchTool: false,
                assetKey: entry.key,
              });
            }}
          />
        ))}
      </div>
    </>
  );
}

function AssetCard({ entry, onSelect }: { entry: AssetItem; onSelect: () => void }) {
  const { job, artifact } = entry;
  const tool = useTool(job.tool);
  const active = useAssetSelected(job.id, entry.key, artifact?.primary === true);
  const busy = job.status === "running" || job.status === "queued";
  const displayName = jobTitle({ title: job.title, label: job.label, tool: job.tool });

  return (
    <button
      type="button"
      className={`asset-card${active ? " active" : ""}`}
      onClick={onSelect}
      draggable={!!artifact}
      onDragStart={(event) => {
        if (!artifact || !event.dataTransfer) return;
        event.dataTransfer.setData(
          "application/x-aigametools-asset",
          JSON.stringify({
            url: artifact.url,
            name: artifact.name,
            type: artifact.type,
            thumbnail: artifact.type === "image" ? artifact.url : job.thumbnail_url,
          })
        );
        event.dataTransfer.effectAllowed = "copy";
      }}
      title={`${displayName} · ${tool?.label || job.tool} · ${job.id}`}
    >
      <span className={`asset-thumb${artifact?.type === "image" ? " media" : ""}`}>
        {busy ? (
          <span className="spinner" />
        ) : artifact ? (
          <ArtifactThumb artifact={artifact} thumbnailUrl={job.thumbnail_url} />
        ) : (
          <IconFile size={20} />
        )}
      </span>
      <span className="asset-name">{displayName}</span>
      <span className="asset-sub">
        {busy ? statusLabel(job) : artifact ? artifact.name : tool?.label || job.tool}
      </span>
      {!busy && job.status !== "done" && job.status !== "queued" && job.status !== "running" && (
        <span className={`asset-state state-${job.status}`}>
          {job.status === "error" ? "erro" : job.status}
        </span>
      )}
    </button>
  );
}

function useAssetSelected(jobId: string, key: string, primary: boolean): boolean {
  const { selectedJobId, selectedAssetKey } = useWorkspace();
  if (selectedJobId !== jobId) return false;
  return selectedAssetKey ? selectedAssetKey === key : primary;
}
