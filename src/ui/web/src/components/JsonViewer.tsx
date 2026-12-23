import { useEffect, useMemo, useState } from "react";
import { formatSize } from "../api/client";
import { useWorkspace } from "../state/store";
import type { Artifact } from "../types";
import { Download, FileJson } from "lucide-react";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; data: unknown }
  | { status: "error" };

/** Stats that make a mesh report readable at a glance (optional, generic). */
const SUMMARY_KEYS = [
  "faces",
  "triangles",
  "vertices",
  "components",
  "non_manifold_edges",
  "boundary_edges",
];

function summaryChips(data: unknown): { key: string; value: string }[] {
  if (typeof data !== "object" || data === null) return [];
  const stats = (data as { stats?: unknown }).stats;
  if (typeof stats !== "object" || stats === null) return [];
  const record = stats as Record<string, unknown>;
  const chips: { key: string; value: string }[] = [];
  for (const key of SUMMARY_KEYS) {
    const value = record[key];
    if (typeof value === "number") chips.push({ key, value: String(value) });
  }
  if (typeof record.watertight === "boolean") {
    chips.unshift({ key: "watertight", value: record.watertight ? "yes" : "no" });
  }
  return chips;
}

/** Read-only JSON report (mesh.inspect and other report-only tools). */
export function JsonArtifactView({ artifact }: { artifact: Artifact }) {
  const { t } = useWorkspace();
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let alive = true;
    setState({ status: "loading" });
    setCopied(false);
    fetch(artifact.url)
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      })
      .then((data) => {
        if (alive) setState({ status: "ready", data });
      })
      .catch(() => {
        if (alive) setState({ status: "error" });
      });
    return () => {
      alive = false;
    };
  }, [artifact.url]);

  const pretty = useMemo(
    () => (state.status === "ready" ? JSON.stringify(state.data, null, 1) : ""),
    [state]
  );
  const chips = useMemo(
    () => (state.status === "ready" ? summaryChips(state.data) : []),
    [state]
  );

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(pretty);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="json-viewer">
      <div className="json-viewer-head">
        <span className="json-viewer-icon">
          <FileJson size={18} />
        </span>
        <div className="json-viewer-title">
          <strong>{artifact.name}</strong>
          <span>
            {artifact.mime || artifact.type} · {formatSize(artifact.size)}
          </span>
        </div>
        <div className="json-viewer-actions">
          <button
            type="button"
            className="btn subtle small"
            onClick={() => void copy()}
            disabled={state.status !== "ready"}
          >
            {copied ? t("Copied") : t("Copy")}
          </button>
          <a className="btn subtle small" href={`${artifact.url}?download=1`} download>
            <Download size={14} /> {t("Download")}
          </a>
        </div>
      </div>

      {chips.length > 0 && (
        <div className="json-viewer-chips">
          {chips.map((chip) => (
            <span
              key={chip.key}
              className={`json-chip${chip.key === "watertight" ? ` is-${chip.value}` : ""}`}
            >
              <span className="json-chip-key">{chip.key.replace(/_/g, " ")}</span>
              <span className="json-chip-value">{chip.value}</span>
            </span>
          ))}
        </div>
      )}

      {state.status === "loading" && <p className="hint">{t("Loading report…")}</p>}
      {state.status === "error" && (
        <p className="hint">{t("Failed to load the report. Download it to inspect it.")}</p>
      )}
      {state.status === "ready" && <pre className="json-viewer-body">{pretty}</pre>}
    </div>
  );
}
