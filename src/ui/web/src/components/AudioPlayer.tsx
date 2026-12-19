import { formatDuration, formatSize } from "../api/client";
import { useAudioTransport } from "../hooks/useAudioTransport";
import { useWorkspace } from "../state/store";
import { Waveform } from "./Waveform";
import {
  IconPlay,
  IconPause,
  IconVolume,
  IconVolumeX,
  IconDownload,
  IconFile,
} from "./icons";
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
            <IconFile size={20} />
          </div>
          <div className="upload-info">
            <div className="upload-name">{assetName(artifact)}</div>
            <div className="upload-size">
              {formatSize(artifact.size)} · {t("could not play in the browser — use the download")}
            </div>
          </div>
          <a className="icon-btn" href={`${artifact.url}?download=1`} title={t("Download")}>
            <IconDownload size={15} />
          </a>
        </div>
      ) : (
        <>
          <div className="ap-top">
            <button type="button" className="ap-play" onClick={toggle} title={playing ? t("Pause") : t("Play audio")}>
              {playing ? <IconPause size={16} /> : <IconPlay size={16} style={{ marginLeft: 2 }} />}
            </button>
            <span className="ap-name">
              {index !== undefined && <b style={{ marginRight: 6 }}>{index}</b>}
              {assetName(artifact)}
            </span>
            <a className="icon-btn" href={`${artifact.url}?download=1`} title={t("Download audio")}>
              <IconDownload size={15} />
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
                {muted ? <IconVolumeX size={14} /> : <IconVolume size={14} />}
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
