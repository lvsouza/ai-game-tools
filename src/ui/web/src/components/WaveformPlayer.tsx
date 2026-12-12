import { useCallback, useEffect, useRef, useState } from "react";
import { formatDuration, formatSize } from "../api/client";
import { Waveform } from "./Waveform";
import { IconPlay, IconPause, IconVolume, IconVolumeX, IconDownload, IconFile } from "./icons";
import type { Artifact } from "../types";

interface WaveformPlayerProps {
  artifact: Artifact;
}

/**
 * Full-viewport audio stage: large real waveform + transport controls
 * (play/pause, seek by click, volume, download).
 */
export function WaveformPlayer({ artifact }: WaveformPlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(0);
  const [position, setPosition] = useState(0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setPlaying(false);
    setPosition(0);
    setDuration(0);
    setFailed(false);
  }, [artifact.url]);

  const toggle = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) void audio.play();
    else audio.pause();
  }, []);

  const seekRatio = useCallback((ratio: number) => {
    const audio = audioRef.current;
    if (!audio || !Number.isFinite(audio.duration)) return;
    audio.currentTime = ratio * audio.duration;
    setPosition(audio.currentTime);
  }, []);

  const progress = duration > 0 ? position / duration : 0;

  return (
    <div className="waveform-player">
      <audio
        ref={audioRef}
        src={artifact.url}
        preload="auto"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onError={() => setFailed(true)}
        onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
        onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
        hidden
      />
      <div className="wp-title">
        <IconFile size={16} />
        <span>{artifact.name}</span>
        <span className="wp-size">{formatSize(artifact.size)}</span>
      </div>
      {failed ? (
        <p className="muted" style={{ fontSize: 13 }}>
          Não foi possível reproduzir no navegador — use o download abaixo.
        </p>
      ) : (
        <Waveform
          url={artifact.url}
          progress={progress}
          onSeek={seekRatio}
          height={120}
        />
      )}
      <div className="wp-controls">
        <button type="button" className="wp-play" onClick={toggle} title={playing ? "Pausar" : "Tocar"}>
          {playing ? <IconPause size={18} /> : <IconPlay size={18} style={{ marginLeft: 2 }} />}
        </button>
        <span className="wp-time">{formatDuration(position)}</span>
        <span className="wp-time muted">{formatDuration(duration)}</span>
        <span style={{ flex: 1 }} />
        <button
          type="button"
          className="icon-btn"
          onClick={() => {
            const audio = audioRef.current;
            if (!audio) return;
            audio.muted = !audio.muted;
            setMuted(audio.muted);
          }}
          title={muted ? "Ativar som" : "Silenciar"}
        >
          {muted ? <IconVolumeX size={15} /> : <IconVolume size={15} />}
        </button>
        <input
          type="range"
          min={0}
          max={1}
          step={0.02}
          value={muted ? 0 : volume}
          onChange={(event) => {
            const audio = audioRef.current;
            if (!audio) return;
            audio.volume = Number(event.target.value);
            audio.muted = false;
            setMuted(false);
            setVolume(Number(event.target.value));
          }}
          className="wp-volume"
        />
        <a className="icon-btn" href={`${artifact.url}?download=1`} title="Baixar áudio">
          <IconDownload size={15} />
        </a>
      </div>
    </div>
  );
}
