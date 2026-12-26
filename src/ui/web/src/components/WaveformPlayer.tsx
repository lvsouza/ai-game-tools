import { formatDuration, formatSize } from "../api/client";
import { useAudioTransport } from "../hooks/useAudioTransport";
import { useOpenAudioEditor } from "../audio/useOpenAudioEditor";
import { useWorkspace } from "../state/store";
import { Waveform } from "./Waveform";
import { Download, File, Pause, Pencil, Play, Volume2, VolumeX } from "lucide-react";
import { assetName } from "../tools/shared";
import type { Artifact } from "../types";

interface WaveformPlayerProps {
  artifact: Artifact;
}

/**
 * Full-viewport audio stage: large real waveform + transport controls
 * (play/pause, seek by click, volume, download).
 */
export function WaveformPlayer({ artifact }: WaveformPlayerProps) {
  const { t } = useWorkspace();
  const { openArtifact: openAudioEditor } = useOpenAudioEditor();
  const {
    audioRef,
    audioProps,
    playing,
    duration,
    position,
    volume,
    muted,
    failed,
    toggle,
    seekRatio,
    toggleMute,
    changeVolume,
    progress,
  } = useAudioTransport(artifact.url);

  return (
    <div className="waveform-player">
      <audio ref={audioRef} {...audioProps} preload="auto" hidden />
      <div className="wp-title">
        <File size={16} />
        <span>{assetName(artifact)}</span>
        <span className="wp-size">{formatSize(artifact.size)}</span>
      </div>
      {failed ? (
        <p className="muted" style={{ fontSize: 13 }}>
          {t("Could not play in the browser — use the download below.")}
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
        <button type="button" className="wp-play" onClick={toggle} title={playing ? t("Pause") : t("Play audio")}>
          {playing ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: 2 }} />}
        </button>
        <span className="wp-time">{formatDuration(position)}</span>
        <span className="wp-time muted">{formatDuration(duration)}</span>
        <span style={{ flex: 1 }} />
        <button type="button" className="icon-btn" onClick={toggleMute} title={muted ? t("Unmute") : t("Mute")}>
          {muted ? <VolumeX size={15} /> : <Volume2 size={15} />}
        </button>
        <input
          type="range"
          min={0}
          max={1}
          step={0.02}
          value={muted ? 0 : volume}
          onChange={(event) => changeVolume(Number(event.target.value))}
          className="wp-volume"
        />
        <button
          type="button"
          className="icon-btn"
          title={t("Edit audio")}
          aria-label={t("Edit audio")}
          onClick={() => void openAudioEditor(artifact)}
        >
          <Pencil size={15} />
        </button>
        <a className="icon-btn" href={`${artifact.url}?download=1`} title={t("Download audio")}>
          <Download size={15} />
        </a>
      </div>
    </div>
  );
}
