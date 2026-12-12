import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Real audio waveform: decodes the artifact with WebAudio, draws min/max peaks
 * on a canvas and supports click-to-seek. Falls back to a flat baseline when
 * decoding is not possible (e.g. unsupported codec in the browser).
 */
export function Waveform({
  url,
  progress = 0,
  onSeek,
  height = 96,
}: {
  url: string;
  /** 0..1 playback position; drawn as the filled portion. */
  progress?: number;
  onSeek?: (ratio: number) => void;
  height?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const peaksRef = useRef<number[] | null>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);

  // Decode + compute peaks once per url.
  useEffect(() => {
    let alive = true;
    peaksRef.current = null;
    setReady(false);
    setFailed(false);
    (async () => {
      try {
        const response = await fetch(url);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const buffer = await response.arrayBuffer();
        const ctx = new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)();
        const audio = await ctx.decodeAudioData(buffer);
        const channel = audio.getChannelData(0);
        const buckets = 360;
        const block = Math.max(1, Math.floor(channel.length / buckets));
        const peaks: number[] = [];
        for (let i = 0; i < buckets; i++) {
          let peak = 0;
          const start = i * block;
          for (let j = start; j < start + block && j < channel.length; j += 8) {
            const value = Math.abs(channel[j]);
            if (value > peak) peak = value;
          }
          peaks.push(peak);
        }
        const max = Math.max(...peaks, 0.01);
        if (!alive) return;
        peaksRef.current = peaks.map((value) => value / max);
        void ctx.close();
        setReady(true);
      } catch {
        if (alive) setFailed(true);
      }
    })();
    return () => {
      alive = false;
    };
  }, [url]);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (canvas.width !== width * ratio || canvas.height !== h * ratio) {
      canvas.width = width * ratio;
      canvas.height = h * ratio;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(ratio, ratio);
    ctx.clearRect(0, 0, width, h);

    const accentColor = getComputedStyle(document.documentElement).getPropertyValue("--accent-2").trim() || "#a78bfa";
    const muted = "rgba(255,255,255,0.14)";
    const peaks = peaksRef.current;
    const barWidth = 2.5;
    const gap = 1.5;
    const count = peaks ? peaks.length : Math.floor(width / (barWidth + gap));
    const filled = Math.round(progress * count);

    for (let i = 0; i < count; i++) {
      const x = peaks ? (i / peaks.length) * width : i * (barWidth + gap);
      const value = peaks ? peaks[i] : 0.5;
      const barHeight = Math.max(2, value * (h - 6));
      ctx.fillStyle = peaks && i < filled ? accentColor : muted;
      if (failed && i >= filled) continue;
      ctx.fillRect(x, (h - barHeight) / 2, barWidth, barHeight);
    }
  }, [progress, failed]);

  useEffect(() => {
    draw();
  }, [draw, ready]);

  useEffect(() => {
    const onResize = () => draw();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [draw]);

  return (
    <div
      className={`waveform${onSeek ? " seekable" : ""}`}
      style={{ height }}
      onClick={
        onSeek
          ? (event) => {
              const rect = event.currentTarget.getBoundingClientRect();
              onSeek(Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width)));
            }
          : undefined
      }
    >
      <canvas ref={canvasRef} style={{ width: "100%", height: "100%", display: "block" }} />
      {!ready && !failed && <span className="waveform-loading">analisando áudio…</span>}
      {failed && <span className="waveform-loading">forma de onda indisponível</span>}
    </div>
  );
}
