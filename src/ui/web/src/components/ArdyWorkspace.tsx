import { useMemo, useState } from "react";
import { Plus, Play, Trash2, Upload, Waypoints, PersonStanding, Film } from "lucide-react";
import { api } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import { LazyModel3DViewer } from "./Model3DViewerLazy";
import type { Artifact, JobSummary } from "../types";

const FPS = 30;
const PX_PER_SECOND = 48;

interface Segment {
  id: string;
  start: number;
  end: number;
  prompt: string;
}

interface Marker {
  id: string;
  time: number;
  type: "root2d" | "fullbody";
  x: number;
  z: number;
  heading: number;
  clipPath?: string;
  clipName?: string;
  frame?: number;
}

interface TimelineClip {
  id: string;
  start: number;
  trimIn: number;
  trimOut: number;
  duration: number;
  path: string;
  motionPath?: string;
  url: string;
  name: string;
}

let counter = 0;
const nextId = (prefix: string) => `${prefix}-${Date.now()}-${counter++}`;

function modelArtifact(job: JobSummary): Artifact | undefined {
  return job.artifacts.find((item) => item.type === "model" && !item.internal);
}

function motionArtifact(job: JobSummary): Artifact | undefined {
  return job.artifacts.find((item) => (item.name || "").endsWith(".npz"));
}

export function ArdyWorkspace() {
  const tool = useTool("animation.ardy");
  const { jobs, getFile, getValue, toast, selectJob, refreshJobs, t } = useWorkspace();
  const [segments, setSegments] = useState<Segment[]>([
    { id: nextId("seg"), start: 0, end: 5, prompt: "" },
  ]);
  const [markers, setMarkers] = useState<Marker[]>([]);
  const [clips, setClips] = useState<TimelineClip[]>([]);
  const [playhead, setPlayhead] = useState(0);
  const [selectedClip, setSelectedClip] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ url: string; name: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const generated = useMemo(
    () =>
      jobs.filter(
        (job) => job.tool === "animation.ardy" && job.status === "done" && modelArtifact(job)
      ),
    [jobs]
  );

  const duration = useMemo(() => {
    const ends = [
      ...segments.map((segment) => segment.end),
      ...clips.map((clip) => clip.start + (clip.trimOut - clip.trimIn)),
      ...markers.map((marker) => marker.time + 1),
    ];
    return Math.max(10, Math.ceil(Math.max(0, ...ends) + 2));
  }, [segments, clips, markers]);

  const targetPath = getFile("animation.ardy", "target")?.path || "";

  const addSegment = () => {
    const start = Math.min(playhead, duration);
    setSegments((current) => [
      ...current,
      { id: nextId("seg"), start, end: start + 5, prompt: "" },
    ]);
  };

  const addWaypoint = () => {
    setMarkers((current) => [
      ...current,
      {
        id: nextId("mark"),
        time: playhead,
        type: "root2d",
        x: 0,
        z: 0,
        heading: 0,
      },
    ]);
  };

  const addKeyframe = () => {
    const clip = clips.find((item) => item.id === selectedClip);
    if (!clip) {
      toast(t("Select a clip in the timeline first."), "error");
      return;
    }
    if (!clip.motionPath) {
      toast(t("This clip has no stored motion file."), "error");
      return;
    }
    const local = Math.max(0, playhead - clip.start);
    const frame = Math.round((clip.trimIn + Math.min(local, clip.trimOut - clip.trimIn)) * FPS);
    setMarkers((current) => [
      ...current,
      {
        id: nextId("mark"),
        time: playhead,
        type: "fullbody",
        x: 0,
        z: 0,
        heading: 0,
        clipPath: clip.motionPath,
        clipName: clip.name,
        frame,
      },
    ]);
  };

  const markerPayload = (segment: Segment) => ({
    version: 1,
    markers: markers
      .filter((marker) => marker.time >= segment.start && marker.time < segment.end)
      .map((marker) => ({
        type: marker.type,
        time: Math.max(0, marker.time - segment.start),
        x: marker.x,
        z: marker.z,
        heading: marker.heading,
        clip: marker.clipPath,
        frame: marker.frame,
      })),
  });

  const submitSegment = async (segment: Segment) => {
    if (!targetPath) {
      toast(t("Upload a rigged model in the form first."), "error");
      return;
    }
    const prompt = segment.prompt.trim();
    if (!prompt) {
      toast(t("Write a prompt for the segment."), "error");
      return;
    }
    setBusy(true);
    try {
      const payload = markerPayload(segment);
      const values: Record<string, unknown> = {
        target: targetPath,
        prompt,
        duration: Math.max(0.5, segment.end - segment.start),
        model: getValue("animation.ardy", "model") || "soma",
        profile: getValue("animation.ardy", "profile") || "low-vram",
        mode: getValue("animation.ardy", "mode") || "retarget",
        map: getValue("animation.ardy", "map") || "auto",
        root_motion: getValue("animation.ardy", "root_motion") !== false,
      };
      if (payload.markers.length > 0) {
        const blob = new Blob([JSON.stringify(payload)], { type: "application/json" });
        const uploaded = await api.upload(blob, `ardy-constraints-${segment.id}.json`);
        values.constraints = uploaded.path;
      }
      const job = await api.createJob({ tool: "animation.ardy", values, advanced: "" });
      selectJob(job.id, { preserveForm: true });
      toast(t("ARDY segment submitted to the queue."), "ok");
      void refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    } finally {
      setBusy(false);
    }
  };

  const exportTimeline = async () => {
    if (!targetPath) {
      toast(t("Upload a rigged model in the form first."), "error");
      return;
    }
    if (clips.length === 0) {
      toast(t("Add at least one generated clip to the timeline."), "error");
      return;
    }
    setBusy(true);
    try {
      const timeline = {
        version: 1,
        fps: FPS,
        clips: clips.map((clip) => ({
          path: clip.path,
          start: clip.start,
          trim_in: clip.trimIn,
          trim_out: clip.trimOut,
        })),
      };
      const blob = new Blob([JSON.stringify(timeline)], { type: "application/json" });
      const uploaded = await api.upload(blob, "ardy-timeline.json");
      const job = await api.createJob({
        tool: "animation.ardy",
        values: {
          target: targetPath,
          timeline: uploaded.path,
          mode: getValue("animation.ardy", "mode") || "retarget",
          map: getValue("animation.ardy", "map") || "auto",
          root_motion: getValue("animation.ardy", "root_motion") !== false,
        },
        advanced: "",
      });
      selectJob(job.id, { preserveForm: true });
      toast(t("Timeline export submitted to the queue."), "ok");
      void refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    } finally {
      setBusy(false);
    }
  };

  const addClip = (job: JobSummary) => {
    const artifact = modelArtifact(job);
    if (!artifact?.path) return;
    const motion = motionArtifact(job);
    const clip: TimelineClip = {
      id: nextId("clip"),
      start: Math.max(0, playhead),
      trimIn: 0,
      trimOut: 5,
      duration: 5,
      path: artifact.path,
      motionPath: motion?.path || undefined,
      url: artifact.url,
      name: artifact.title || artifact.name,
    };
    setClips((current) => [...current, clip]);
    setSelectedClip(clip.id);
    setPreview({ url: clip.url, name: clip.name });
  };

  const rulerTicks = useMemo(
    () => Array.from({ length: Math.floor(duration) + 1 }, (_, index) => index),
    [duration]
  );

  const blockLeft = (seconds: number) => seconds * PX_PER_SECOND;

  return (
    <section className="viewport ardy-workspace" style={{ display: "block", overflow: "auto" }}>
      <div className="ardy-layout" style={{ display: "grid", gap: 12, padding: 16 }}>
        <header style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <h2 style={{ margin: 0, fontSize: 15 }}>{tool?.label || "ARDY motion"}</h2>
          <span className="hint" style={{ marginLeft: "auto" }}>
            {t("Timeline: author constraints and arrange generated clips.")}
          </span>
          <button
            type="button"
            className="btn subtle small"
            onClick={exportTimeline}
            disabled={busy || clips.length === 0}
          >
            <Upload size={14} /> {t("Export timeline")}
          </button>
        </header>

        <div
          style={{
            height: 260,
            borderRadius: 10,
            overflow: "hidden",
            border: "1px solid var(--border, #2a3142)",
          }}
        >
          {preview ? (
            <LazyModel3DViewer url={preview.url} name={preview.name} chromeless />
          ) : (
            <div className="empty-state" style={{ height: "100%" }}>
              <Film size={28} />
              <span>{t("Select a generated clip to preview it here.")}</span>
            </div>
          )}
        </div>

        <div
          style={{
            border: "1px solid var(--border, #2a3142)",
            borderRadius: 10,
            overflow: "auto",
          }}
        >
          <div
            style={{
              display: "flex",
              gap: 8,
              padding: "8px 10px",
              borderBottom: "1px solid var(--border, #2a3142)",
              flexWrap: "wrap",
            }}
          >
            <button type="button" className="btn subtle small" onClick={addSegment}>
              <Plus size={13} /> {t("Segment")}
            </button>
            <button type="button" className="btn subtle small" onClick={addWaypoint}>
              <Waypoints size={13} /> {t("Waypoint")}
            </button>
            <button type="button" className="btn subtle small" onClick={addKeyframe}>
              <PersonStanding size={13} /> {t("Pose keyframe")}
            </button>
            <span className="hint" style={{ marginLeft: "auto" }}>
              {t("Playhead: {time}s", { time: playhead.toFixed(2) })}
            </span>
          </div>

          <div style={{ minWidth: 720, padding: 10 }}>
            <div
              style={{ position: "relative", height: 22, cursor: "crosshair" }}
              onClick={(event) => {
                const rect = event.currentTarget.getBoundingClientRect();
                setPlayhead(Math.max(0, (event.clientX - rect.left) / PX_PER_SECOND));
              }}
            >
              {rulerTicks.map((tick) => (
                <span
                  key={tick}
                  style={{
                    position: "absolute",
                    left: blockLeft(tick),
                    fontSize: 10,
                    opacity: 0.7,
                    transform: "translateX(2px)",
                  }}
                >
                  {tick}s
                </span>
              ))}
            </div>

            {[
              {
                key: "segments",
                label: t("Prompt"),
                blocks: segments.map((segment) => (
                  <div
                    key={segment.id}
                    style={{
                      position: "absolute",
                      left: blockLeft(segment.start),
                      width: Math.max(8, blockLeft(segment.end - segment.start)),
                      top: 4,
                      bottom: 4,
                      borderRadius: 6,
                      background: "color-mix(in srgb, var(--accent, #7c6cff) 35%, transparent)",
                      border: "1px solid var(--accent, #7c6cff)",
                      fontSize: 10,
                      padding: "2px 6px",
                      overflow: "hidden",
                      whiteSpace: "nowrap",
                      textOverflow: "ellipsis",
                    }}
                    title={segment.prompt || t("empty prompt")}
                  >
                    {segment.prompt || t("empty prompt")}
                  </div>
                )),
              },
              {
                key: "markers",
                label: t("Constraints"),
                blocks: markers.map((marker) => (
                  <div
                    key={marker.id}
                    title={`${marker.type} @ ${marker.time.toFixed(2)}s`}
                    onClick={() => setPlayhead(marker.time)}
                    style={{
                      position: "absolute",
                      left: blockLeft(marker.time),
                      top: 7,
                      width: 12,
                      height: 12,
                      transform: "rotate(45deg)",
                      background: marker.type === "root2d" ? "#eab308" : "#22c55e",
                      borderRadius: 2,
                      cursor: "pointer",
                    }}
                  />
                )),
              },
              {
                key: "clips",
                label: t("Clips"),
                blocks: clips.map((clip) => (
                  <div
                    key={clip.id}
                    onClick={() => {
                      setSelectedClip(clip.id);
                      setPreview({ url: clip.url, name: clip.name });
                    }}
                    style={{
                      position: "absolute",
                      left: blockLeft(clip.start),
                      width: Math.max(8, blockLeft(clip.trimOut - clip.trimIn)),
                      top: 4,
                      bottom: 4,
                      borderRadius: 6,
                      cursor: "pointer",
                      background:
                        selectedClip === clip.id
                          ? "color-mix(in srgb, #22c55e 45%, transparent)"
                          : "color-mix(in srgb, #22c55e 22%, transparent)",
                      border: "1px solid #22c55e",
                      fontSize: 10,
                      padding: "2px 6px",
                      overflow: "hidden",
                      whiteSpace: "nowrap",
                      textOverflow: "ellipsis",
                    }}
                    title={clip.name}
                  >
                    {clip.name}
                  </div>
                )),
              },
            ].map((lane) => (
              <div
                key={lane.key}
                style={{ display: "grid", gridTemplateColumns: "90px 1fr", gap: 8, marginTop: 6 }}
              >
                <span className="hint" style={{ alignSelf: "center" }}>
                  {lane.label}
                </span>
                <div style={{ position: "relative", height: 30, background: "rgba(255,255,255,0.03)", borderRadius: 6 }}>
                  {lane.blocks}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          <div>
            <h3 style={{ fontSize: 12, margin: "0 0 6px" }}>{t("Prompt segments")}</h3>
            {segments.map((segment) => (
              <div
                key={segment.id}
                style={{
                  display: "grid",
                  gap: 6,
                  padding: 8,
                  marginBottom: 8,
                  border: "1px solid var(--border, #2a3142)",
                  borderRadius: 8,
                }}
              >
                <input
                  type="text"
                  placeholder={t("A person walks forward.")}
                  value={segment.prompt}
                  onChange={(event) =>
                    setSegments((current) =>
                      current.map((item) =>
                        item.id === segment.id ? { ...item, prompt: event.target.value } : item
                      )
                    )
                  }
                />
                <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                  <input
                    type="number"
                    min={0}
                    step={0.5}
                    value={segment.start}
                    onChange={(event) =>
                      setSegments((current) =>
                        current.map((item) =>
                          item.id === segment.id
                            ? { ...item, start: Number(event.target.value) }
                            : item
                        )
                      )
                    }
                    style={{ width: 70 }}
                  />
                  <span>→</span>
                  <input
                    type="number"
                    min={0.5}
                    step={0.5}
                    value={segment.end}
                    onChange={(event) =>
                      setSegments((current) =>
                        current.map((item) =>
                          item.id === segment.id ? { ...item, end: Number(event.target.value) } : item
                        )
                      )
                    }
                    style={{ width: 70 }}
                  />
                  <button
                    type="button"
                    className="btn primary small"
                    disabled={busy}
                    onClick={() => submitSegment(segment)}
                  >
                    <Play size={13} /> {t("Generate")}
                  </button>
                  <button
                    type="button"
                    className="btn subtle small"
                    onClick={() =>
                      setSegments((current) => current.filter((item) => item.id !== segment.id))
                    }
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div>
            <h3 style={{ fontSize: 12, margin: "0 0 6px" }}>{t("Generated clips")}</h3>
            {generated.length === 0 && (
              <p className="hint">{t("No ARDY result yet. Generate a segment to see clips here.")}</p>
            )}
            {generated.map((job) => {
              const artifact = modelArtifact(job);
              if (!artifact) return null;
              return (
                <div
                  key={job.id}
                  style={{
                    display: "flex",
                    gap: 6,
                    alignItems: "center",
                    padding: 6,
                    marginBottom: 6,
                    border: "1px solid var(--border, #2a3142)",
                    borderRadius: 8,
                  }}
                >
                  <span style={{ flex: 1, fontSize: 11, overflow: "hidden", textOverflow: "ellipsis" }}>
                    {artifact.title || artifact.name}
                  </span>
                  <button
                    type="button"
                    className="btn subtle small"
                    onClick={() => setPreview({ url: artifact.url, name: artifact.title || artifact.name })}
                  >
                    <Play size={12} />
                  </button>
                  <button type="button" className="btn subtle small" onClick={() => addClip(job)}>
                    <Plus size={12} />
                  </button>
                </div>
              );
            })}

            <h3 style={{ fontSize: 12, margin: "12px 0 6px" }}>{t("Constraints")}</h3>
            {markers.length === 0 && <p className="hint">{t("No constraints yet.")}</p>}
            {markers.map((marker) => (
              <div
                key={marker.id}
                style={{
                  display: "flex",
                  gap: 6,
                  alignItems: "center",
                  padding: 6,
                  marginBottom: 6,
                  border: "1px solid var(--border, #2a3142)",
                  borderRadius: 8,
                  fontSize: 11,
                }}
              >
                <span style={{ flex: 1 }}>
                  {marker.type === "root2d" ? t("Root waypoint") : t("Pose keyframe")} @{" "}
                  {marker.time.toFixed(2)}s
                </span>
                {marker.type === "root2d" && (
                  <>
                    <input
                      type="number"
                      step={0.1}
                      value={marker.x}
                      onChange={(event) =>
                        setMarkers((current) =>
                          current.map((item) =>
                            item.id === marker.id ? { ...item, x: Number(event.target.value) } : item
                          )
                        )
                      }
                      style={{ width: 60 }}
                      title="X"
                    />
                    <input
                      type="number"
                      step={0.1}
                      value={marker.z}
                      onChange={(event) =>
                        setMarkers((current) =>
                          current.map((item) =>
                            item.id === marker.id ? { ...item, z: Number(event.target.value) } : item
                          )
                        )
                      }
                      style={{ width: 60 }}
                      title="Z"
                    />
                    <input
                      type="number"
                      step={5}
                      value={marker.heading}
                      onChange={(event) =>
                        setMarkers((current) =>
                          current.map((item) =>
                            item.id === marker.id
                              ? { ...item, heading: Number(event.target.value) }
                              : item
                          )
                        )
                      }
                      style={{ width: 60 }}
                      title={t("Heading (degrees)")}
                    />
                  </>
                )}
                {marker.type === "fullbody" && (
                  <span className="hint" style={{ maxWidth: 140, overflow: "hidden", textOverflow: "ellipsis" }}>
                    {marker.clipName} #{marker.frame}
                  </span>
                )}
                <button
                  type="button"
                  className="btn subtle small"
                  onClick={() =>
                    setMarkers((current) => current.filter((item) => item.id !== marker.id))
                  }
                >
                  <Trash2 size={12} />
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
