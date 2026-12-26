import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  RotateCcw,
  SlidersHorizontal,
} from "lucide-react";
import { formatDuration } from "../../api/client";
import { audioEditorStore } from "../../audio/audioEditorStore";
import {
  decodeAudioUrl,
  editedDuration,
  effectiveTrimEnd,
  keepIntervals,
  mapEditedToOriginal,
  mapOriginalToEdited,
  renderEditedBuffer,
  type DecodedAudio,
  type TimeRange,
} from "../../audio/audioPreview";
import { AUDIO_FORMATS, type AudioFormat } from "../../audio/types";
import { useAudioEditor } from "../../audio/useAudioEditor";
import { useWorkspace } from "../../state/store";
import { AudioTimeline } from "./AudioTimeline";

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

export function AudioEditor() {
  const snapshot = useAudioEditor();
  const { t } = useWorkspace();
  const source = snapshot.source;
  const edits = snapshot.edits;
  const [decoded, setDecoded] = useState<DecodedAudio | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewBuffer, setPreviewBuffer] = useState<AudioBuffer | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [playhead, setPlayhead] = useState(0);
  const [selection, setSelection] = useState<TimeRange | null>(null);

  const audioCtxRef = useRef<AudioContext | null>(null);
  const sourceNodeRef = useRef<AudioBufferSourceNode | null>(null);
  const startedAtRef = useRef(0);
  const rafRef = useRef(0);

  const stopPlayback = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = 0;
    }
    const node = sourceNodeRef.current;
    sourceNodeRef.current = null;
    if (node) {
      try {
        node.onended = null;
        node.stop();
      } catch {
        /* already stopped */
      }
      try {
        node.disconnect();
      } catch {
        /* ignore */
      }
    }
    setPlaying(false);
  }, []);

  useEffect(() => {
    let alive = true;
    stopPlayback();
    setDecoded(null);
    setPreviewBuffer(null);
    setError(null);
    setSelection(null);
    setPlayhead(0);
    if (!source?.url) {
      setLoading(false);
      return;
    }
    setLoading(true);
    decodeAudioUrl(source.url)
      .then((result) => {
        if (!alive) return;
        setDecoded(result);
        audioEditorStore.setAudioInfo(result.duration, result.sampleRate, result.channels);
        setLoading(false);
      })
      .catch((err) => {
        if (!alive) return;
        setError(err instanceof Error ? err.message : String(err));
        setLoading(false);
      });
    return () => {
      alive = false;
      stopPlayback();
    };
  }, [source?.url, stopPlayback]);

  useEffect(() => {
    if (!decoded) return;
    let alive = true;
    stopPlayback();
    setPreviewLoading(true);
    const timer = window.setTimeout(() => {
      renderEditedBuffer(decoded.buffer, edits)
        .then((buffer) => {
          if (!alive) return;
          setPreviewBuffer(buffer);
          setPreviewLoading(false);
        })
        .catch(() => {
          if (!alive) return;
          setPreviewLoading(false);
        });
    }, 120);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [decoded, edits, stopPlayback]);

  useEffect(() => {
    return () => {
      stopPlayback();
      const ctx = audioCtxRef.current;
      audioCtxRef.current = null;
      if (ctx) void ctx.close().catch(() => undefined);
    };
  }, [stopPlayback]);

  const duration = decoded?.duration || 0;
  const intervals = useMemo(() => keepIntervals(edits, duration), [edits, duration]);
  const totalEdited = useMemo(() => editedDuration(edits, duration), [edits, duration]);
  const playheadOriginal = useMemo(
    () => mapEditedToOriginal(intervals, playhead),
    [intervals, playhead]
  );

  useEffect(() => {
    if (previewBuffer && playhead > previewBuffer.duration) {
      setPlayhead(previewBuffer.duration);
    }
  }, [previewBuffer, playhead]);

  const togglePlay = () => {
    if (playing) {
      stopPlayback();
      return;
    }
    if (!previewBuffer) return;
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = audioCtxRef.current || new AudioCtx();
    audioCtxRef.current = ctx;
    void ctx.resume();
    const node = ctx.createBufferSource();
    node.buffer = previewBuffer;
    node.connect(ctx.destination);
    const startOffset = playhead >= previewBuffer.duration - 0.01 ? 0 : playhead;
    if (startOffset === 0) setPlayhead(0);
    node.start(0, startOffset);
    sourceNodeRef.current = node;
    startedAtRef.current = ctx.currentTime - startOffset;
    setPlaying(true);
    const tick = () => {
      const elapsed = ctx.currentTime - startedAtRef.current;
      if (elapsed >= previewBuffer.duration) {
        setPlayhead(previewBuffer.duration);
        setPlaying(false);
        sourceNodeRef.current = null;
        return;
      }
      setPlayhead(Math.max(0, elapsed));
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    node.onended = () => {
      if (sourceNodeRef.current === node) {
        sourceNodeRef.current = null;
        setPlaying(false);
      }
    };
  };

  const updateTrim = (patch: { trimStart?: number; trimEnd?: number }) => {
    audioEditorStore.updateEdits(patch);
  };

  const cutSelection = () => {
    if (!selection || selection.end - selection.start < 0.01) return;
    audioEditorStore.addCut(selection.start, selection.end);
    setSelection(null);
  };

  const seekOriginal = (time: number) => {
    let edited = mapOriginalToEdited(intervals, time);
    if (edited === null) {
      if (intervals.length === 0) return;
      let nearest = intervals[0].start;
      let bestDistance = Infinity;
      for (const range of intervals) {
        for (const edge of [range.start, range.end]) {
          const distance = Math.abs(edge - time);
          if (distance < bestDistance) {
            bestDistance = distance;
            nearest = edge;
          }
        }
      }
      edited = mapOriginalToEdited(intervals, nearest);
      if (edited === null) return;
    }
    stopPlayback();
    setPlayhead(edited);
  };

  const closeEditor = () => {
    stopPlayback();
    audioEditorStore.closeEditor();
  };

  const resetEdits = () => {
    stopPlayback();
    setSelection(null);
    setPlayhead(0);
    audioEditorStore.resetEdits();
  };

  const trimEndValue = duration > 0 ? effectiveTrimEnd(edits, duration) : 0;
  const meta = decoded
    ? `${formatDuration(duration)} · ${decoded.sampleRate} Hz · ${decoded.channels}ch`
    : duration > 0
      ? formatDuration(duration)
      : t("loading…");

  return (
    <section className="audio-studio" aria-label={t("Audio editor")}>
      <header className="audio-studio-toolbar">
        <div className="audio-title">
          <span className="audio-title-icon">
            <SlidersHorizontal size={17} />
          </span>
          <div>
            <strong>{t("Audio editor")}</strong>
            <span className="audio-title-sub" title={source?.name}>
              {source?.name || t("Audio")} · {meta}
            </span>
          </div>
        </div>
        <div className="audio-studio-actions">
          <button
            type="button"
            className="btn subtle small"
            onClick={resetEdits}
            disabled={loading || !decoded}
            title={t("Reset all edits")}
          >
            <RotateCcw size={14} /> {t("Reset edits")}
          </button>
          <button type="button" className="btn subtle small" onClick={closeEditor}>
            <ArrowLeft size={14} /> {t("Back to preview")}
          </button>
        </div>
      </header>

      {loading && (
        <div className="audio-studio-state">
          <span className="spinner large" />
          <p>{t("Decoding audio…")}</p>
        </div>
      )}

      {error && !loading && (
        <div className="audio-studio-state">
          <div className="error-banner">
            {t("Could not decode the audio: {error}", { error })}
          </div>
        </div>
      )}

      {decoded && !loading && !error && (
        <>
          <div className="audio-timeline-dock">
            <AudioTimeline
              peaks={decoded.peaks}
              duration={duration}
              edits={edits}
              selection={selection}
              playheadOriginal={playheadOriginal}
              playheadEdited={playhead}
              totalEdited={totalEdited}
              playing={playing}
              previewLoading={previewLoading}
              canPlay={Boolean(previewBuffer)}
              onTogglePlay={togglePlay}
              onSelectionChange={setSelection}
              onTrimChange={updateTrim}
              onSeekOriginal={seekOriginal}
              onCutSelection={cutSelection}
            />
          </div>

          <div className="audio-adjustments" aria-label={t("Audio adjustments")}>
            <div className="audio-adjust-column">
              <section className="audio-adjust-card">
                <h3>{t("Trim")}</h3>
                <div className="audio-adjust-row">
                  <label className="audio-adjust-field">
                    <span>{t("Start (s)")}</span>
                    <input
                      type="number"
                      min={0}
                      max={Math.max(0, trimEndValue - 0.01)}
                      step={0.01}
                      value={Number(edits.trimStart.toFixed(3))}
                      onChange={(event) => {
                        const value = Number(event.target.value);
                        if (!Number.isFinite(value)) return;
                        updateTrim({
                          trimStart: clamp(value, 0, Math.max(0, trimEndValue - 0.01)),
                        });
                      }}
                    />
                  </label>
                  <label className="audio-adjust-field">
                    <span>{t("End (s)")}</span>
                    <input
                      type="number"
                      min={Math.min(duration, edits.trimStart + 0.01)}
                      max={duration}
                      step={0.01}
                      value={Number(trimEndValue.toFixed(3))}
                      onChange={(event) => {
                        const value = Number(event.target.value);
                        if (!Number.isFinite(value)) return;
                        const next = clamp(
                          value,
                          Math.min(duration, edits.trimStart + 0.01),
                          duration
                        );
                        updateTrim({ trimEnd: next >= duration - 0.001 ? 0 : next });
                      }}
                    />
                  </label>
                </div>
                <p className="hint">
                  {t("Kept duration: {duration}", { duration: formatDuration(totalEdited) })}
                </p>
              </section>

              <section className="audio-adjust-card audio-adjust-card-format">
                <h3>{t("Output format")}</h3>
                <select
                  className="audio-adjust-select"
                  value={edits.format}
                  onChange={(event) =>
                    audioEditorStore.updateEdits({
                      format: event.target.value as AudioFormat,
                    })
                  }
                >
                  {AUDIO_FORMATS.map((format) => (
                    <option key={format} value={format}>
                      {format.toUpperCase()}
                    </option>
                  ))}
                </select>
              </section>
            </div>

            <section className="audio-adjust-card audio-adjust-card-wide">
              <h3>{t("Volume and equalization")}</h3>
              <label className="audio-adjust-field">
                <span>{t("Volume (dB)")}</span>
                <div className="audio-adjust-slider">
                  <input
                    type="range"
                    min={-24}
                    max={12}
                    step={0.5}
                    value={edits.gainDb}
                    onChange={(event) =>
                      audioEditorStore.updateEdits({ gainDb: Number(event.target.value) })
                    }
                  />
                  <input
                    type="number"
                    min={-24}
                    max={12}
                    step={0.5}
                    value={edits.gainDb}
                    onChange={(event) => {
                      const value = Number(event.target.value);
                      if (Number.isFinite(value)) {
                        audioEditorStore.updateEdits({ gainDb: clamp(value, -24, 12) });
                      }
                    }}
                  />
                </div>
              </label>
              {(
                [
                  ["eqLowDb", "Low (dB)"],
                  ["eqMidDb", "Mid (dB)"],
                  ["eqHighDb", "High (dB)"],
                ] as const
              ).map(([key, label]) => (
                <label className="audio-adjust-field" key={key}>
                  <span>{t(label)}</span>
                  <div className="audio-adjust-slider">
                    <input
                      type="range"
                      min={-12}
                      max={12}
                      step={0.5}
                      value={edits[key]}
                      onChange={(event) =>
                        audioEditorStore.updateEdits({ [key]: Number(event.target.value) })
                      }
                    />
                    <input
                      type="number"
                      min={-12}
                      max={12}
                      step={0.5}
                      value={edits[key]}
                      onChange={(event) => {
                        const value = Number(event.target.value);
                        if (Number.isFinite(value)) {
                          audioEditorStore.updateEdits({ [key]: clamp(value, -12, 12) });
                        }
                      }}
                    />
                  </div>
                </label>
              ))}
              <label className="audio-adjust-check">
                <input
                  type="checkbox"
                  checked={edits.normalize}
                  onChange={(event) =>
                    audioEditorStore.updateEdits({ normalize: event.target.checked })
                  }
                />
                <span>{t("Normalize volume (loudness)")}</span>
              </label>
            </section>
          </div>
        </>
      )}

      <footer className="audio-studio-footer">
        <span>
          {decoded
            ? t("{cuts} cut(s) · kept {kept} of {total}", {
                cuts: edits.cuts.length,
                kept: formatDuration(totalEdited),
                total: formatDuration(duration),
              })
            : ""}
        </span>
        <span>
          {t(
            "The preview approximates the final result; the render job applies the exact processing and chosen format."
          )}
        </span>
      </footer>
    </section>
  );
}
