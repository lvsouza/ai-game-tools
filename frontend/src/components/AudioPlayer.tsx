import { useCallback, useEffect, useRef, useState } from "react";
import { formatDuration, formatSize } from "../api/client";
import {
  IconPlay,
  IconPause,
  IconVolume,
  IconVolumeX,
  IconDownload,
  IconFile,
} from "./icons";
import type { Artifact } from "../types";

interface AudioPlayerProps {
  artifact: Artifact;
  /** Optional index label when showing multiple results. */
  index?: number;
}

/** Modern player over the artifact audio stream: play/pause, seek, volume, download. */
export function AudioPlayer({ artifact, index }: AudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(0);
  const [position, setPosition] = useState(0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    // Reset when the artifact changes.
    setPlaying(false);
    setPosition(0);
    setDuration(0);
    setFailed(false);
  }, [artifact.url]);

  const toggle = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) {
      void audio.play();
    } else {
      audio.pause();
    }
  }, []);

  const seek = useCallback((event: React.MouseEvent<HTMLDivElement>) => {
    const audio = audioRef.current;
    if (!audio || !Number.isFinite(audio.duration)) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
    audio.currentTime = ratio * audio.duration;
    setPosition(audio.currentTime);
  }, []);

  const progress = duration > 0 ? (position / duration) * 100 : 0;

  return (
    <div className="audio-player">
      <audio
        ref={audioRef}
        src={artifact.url}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onError={() => setFailed(true)}
        onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
        onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
        onVolumeChange={(event) => setVolume(event.currentTarget.volume)}
        hidden={failed}
      />
      {failed ? (
        <div className="upload-filled" style={{ padding: "10px 12px" }}>
          <div className="upload-thumb placeholder">
            <IconFile size={20} />
          </div>
          <div className="upload-info">
            <div className="upload-name">{artifact.name}</div>
            <div className="upload-size">
              {formatSize(artifact.size)} · não foi possível reproduzir no navegador — use o download
            </div>
          </div>
          <a className="icon-btn" href={`${artifact.url}?download=1`} title="Baixar">
            <IconDownload size={15} />
          </a>
        </div>
      ) : (
        <>
          <div className="ap-top">
            <button type="button" className="ap-play" onClick={toggle} title={playing ? "Pausar" : "Tocar"}>
              {playing ? <IconPause size={16} /> : <IconPlay size={16} style={{ marginLeft: 2 }} />}
            </button>
            <span className="ap-name">
              {index !== undefined && <b style={{ marginRight: 6 }}>{index}</b>}
              {artifact.name}
            </span>
            <a className="icon-btn" href={`${artifact.url}?download=1`} title="Baixar áudio">
              <IconDownload size={15} />
            </a>
          </div>
          <div className="ap-track" onClick={seek} role="slider" aria-valuenow={progress}>
            <div className="ap-fill" style={{ width: `${progress}%` }} />
            <div className="ap-knob" style={{ left: `${progress}%` }} />
          </div>
          <div className="ap-bottom">
            <span>{formatDuration(position)}</span>
            <span className="spacer" />
            <span>{formatDuration(duration)}</span>
            <div className="ap-volume">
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
                {muted ? <IconVolumeX size={14} /> : <IconVolume size={14} />}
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
                }}
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
