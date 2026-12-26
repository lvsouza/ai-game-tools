import { formatDuration, formatSize } from "../api/client";
import { useAudioTransport } from "../hooks/useAudioTransport";
import { useOpenAudioEditor } from "../audio/useOpenAudioEditor";
import { useWorkspace } from "../state/store";
import { Waveform } from "./Waveform";
import { Download, File, Pause, Pencil, Play, Volume2, VolumeX } from "lucide-react";
import { assetName } from "../tools/shared";
import type { Artifact } from "../types";

interface AudioPlayerProps {
  artifact: Artifact;
  /** Optional index label when showing multiple results. */
  index?: number;
}

/** Modern player over the artifact audio stream: play/pause, waveform seek, volume, download. */
export function AudioPlayer({ artifact, index }: AudioPlayerProps) {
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
    <div className="audio-player">
      <audio ref={audioRef} {...audioProps} preload="metadata" hidden={failed} />
      {failed ? (
        <div className="upload-filled" style={{ padding: "10px 12px" }}>
          <div className="upload-thumb placeholder">
            <File size={20} />
          </div>
          <div className="upload-info">
            <div className="upload-name">{assetName(artifact)}</div>
            <div className="upload-size">
              {formatSize(artifact.size)} · {t("could not play in the browser — use the download")}
            </div>
          </div>
          <button
            type="button"
            className="icon-btn"
            title={t("Edit audio")}
            aria-label={t("Edit audio")}
            onClick={() => void openAudioEditor(artifact)}
          >
            <Pencil size={15} />
          </button>
          <a className="icon-btn" href={`${artifact.url}?download=1`} title={t("Download")}>
            <Download size={15} />
          </a>
        </div>
      ) : (
        <>
          <div className="ap-top">
            <button type="button" className="ap-play" onClick={toggle} title={playing ? t("Pause") : t("Play audio")}>
              {playing ? <Pause size={16} /> : <Play size={16} style={{ marginLeft: 2 }} />}
            </button>
            <span className="ap-name">
              {index !== undefined && <b style={{ marginRight: 6 }}>{index}</b>}
              {assetName(artifact)}
            </span>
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
          <div className="ap-waveform">
            <Waveform url={artifact.url} progress={progress} onSeek={seekRatio} height={48} />
          </div>
          <div className="ap-bottom">
            <span>{formatDuration(position)}</span>
            <span className="spacer" />
            <span>{formatDuration(duration)}</span>
            <div className="ap-volume">
              <button type="button" className="icon-btn" onClick={toggleMute} title={muted ? t("Unmute") : t("Mute")}>
                {muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
              </button>
              <input
                type="range"
                min={0}
                max={1}
                step={0.02}
                value={muted ? 0 : volume}
                onChange={(event) => changeVolume(Number(event.target.value))}
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
