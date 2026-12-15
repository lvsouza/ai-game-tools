import { useCallback, useEffect, useRef, useState } from "react";

/** Shared HTMLAudioElement transport: play/pause, seek, time and volume. */
export function useAudioTransport(url: string) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const seekingRef = useRef(false);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(0);
  const [position, setPosition] = useState(0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    seekingRef.current = false;
    setPlaying(false);
    setPosition(0);
    setDuration(0);
    setFailed(false);
  }, [url]);

  const toggle = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) void audio.play();
    else audio.pause();
  }, []);

  const seekRatio = useCallback(
    (ratio: number) => {
      const audio = audioRef.current;
      if (!audio) return;
      const audioDuration =
        Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : duration;
      if (!Number.isFinite(audioDuration) || audioDuration <= 0) return;
      const clamped = Math.min(1, Math.max(0, ratio));
      const target = clamped * audioDuration;
      seekingRef.current = true;
      try {
        audio.currentTime = target;
      } catch {
        seekingRef.current = false;
        return;
      }
      setPosition(target);
    },
    [duration]
  );

  const toggleMute = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.muted = !audio.muted;
    setMuted(audio.muted);
  }, []);

  const changeVolume = useCallback((value: number) => {
    const audio = audioRef.current;
    if (!audio) return;
    const next = Math.min(1, Math.max(0, value));
    audio.volume = next;
    audio.muted = false;
    setVolume(next);
    setMuted(false);
  }, []);

  const audioProps = {
    src: url,
    onPlay: () => setPlaying(true),
    onPause: () => setPlaying(false),
    onEnded: () => {
      setPlaying(false);
      seekingRef.current = false;
    },
    onError: () => setFailed(true),
    onLoadedMetadata: (event: React.SyntheticEvent<HTMLAudioElement>) => {
      const audio = event.currentTarget;
      seekingRef.current = false;
      if (Number.isFinite(audio.duration)) setDuration(audio.duration);
      setPosition(audio.currentTime);
    },
    onDurationChange: (event: React.SyntheticEvent<HTMLAudioElement>) => {
      const audio = event.currentTarget;
      if (Number.isFinite(audio.duration)) setDuration(audio.duration);
    },
    onTimeUpdate: (event: React.SyntheticEvent<HTMLAudioElement>) => {
      if (!seekingRef.current) setPosition(event.currentTarget.currentTime);
    },
    onSeeked: (event: React.SyntheticEvent<HTMLAudioElement>) => {
      const audio = event.currentTarget;
      seekingRef.current = false;
      if (Number.isFinite(audio.duration)) setDuration(audio.duration);
      setPosition(audio.currentTime);
    },
  };

  return {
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
    progress: duration > 0 ? Math.min(1, Math.max(0, position / duration)) : 0,
  };
}
