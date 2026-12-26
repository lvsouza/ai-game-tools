import type { AudioEditState } from "./types";

export interface DecodedAudio {
  buffer: AudioBuffer;
  peaks: number[];
  duration: number;
  sampleRate: number;
  channels: number;
}

export interface TimeRange {
  start: number;
  end: number;
}

function audioContextCtor(): typeof AudioContext {
  return (
    window.AudioContext ||
    (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
  );
}

export function effectiveTrimEnd(edits: AudioEditState, duration: number): number {
  if (!Number.isFinite(duration) || duration <= 0) return 0;
  if (edits.trimEnd > 0 && edits.trimEnd < duration) return Math.min(duration, edits.trimEnd);
  return duration;
}

export function keepIntervals(edits: AudioEditState, duration: number): TimeRange[] {
  if (!Number.isFinite(duration) || duration <= 0) return [];
  const start = Math.max(0, Math.min(edits.trimStart, duration));
  const end = effectiveTrimEnd(edits, duration);
  if (end <= start) return [];
  const cuts = edits.cuts
    .map((cut) => ({
      start: Math.max(start, Math.min(cut.start, end)),
      end: Math.max(start, Math.min(cut.end, end)),
    }))
    .filter((cut) => cut.end - cut.start > 0.0005)
    .sort((a, b) => a.start - b.start);
  const intervals: TimeRange[] = [];
  let cursor = start;
  for (const cut of cuts) {
    if (cut.start > cursor + 0.0005) intervals.push({ start: cursor, end: cut.start });
    cursor = Math.max(cursor, cut.end);
  }
  if (end > cursor + 0.0005) intervals.push({ start: cursor, end });
  return intervals;
}

export function editedDuration(edits: AudioEditState, duration: number): number {
  return keepIntervals(edits, duration).reduce((sum, range) => sum + (range.end - range.start), 0);
}

export function mapEditedToOriginal(
  intervals: TimeRange[],
  editedTime: number
): number {
  let remaining = Math.max(0, editedTime);
  for (const range of intervals) {
    const length = range.end - range.start;
    if (remaining <= length) return range.start + remaining;
    remaining -= length;
  }
  return intervals.length > 0 ? intervals[intervals.length - 1].end : 0;
}

export function mapOriginalToEdited(
  intervals: TimeRange[],
  originalTime: number
): number | null {
  let offset = 0;
  for (const range of intervals) {
    if (originalTime >= range.start && originalTime <= range.end) {
      return offset + (originalTime - range.start);
    }
    offset += range.end - range.start;
  }
  return null;
}

export function computePeaks(buffer: AudioBuffer, buckets = 420): number[] {
  const channels = Math.max(1, buffer.numberOfChannels);
  const length = buffer.length;
  const block = Math.max(1, Math.floor(length / buckets));
  const peaks: number[] = [];
  const data: Float32Array[] = [];
  for (let channel = 0; channel < channels; channel += 1) {
    data.push(buffer.getChannelData(channel));
  }
  for (let index = 0; index < buckets; index += 1) {
    const start = index * block;
    const end = Math.min(length, start + block);
    let peak = 0;
    for (let cursor = start; cursor < end; cursor += 8) {
      for (const channel of data) {
        const value = Math.abs(channel[cursor] || 0);
        if (value > peak) peak = value;
      }
    }
    peaks.push(peak);
  }
  const max = Math.max(...peaks, 0.01);
  return peaks.map((value) => value / max);
}

export async function decodeAudioUrl(url: string): Promise<DecodedAudio> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const arrayBuffer = await response.arrayBuffer();
  const ctx = new (audioContextCtor())();
  try {
    const buffer = await ctx.decodeAudioData(arrayBuffer.slice(0));
    return {
      buffer,
      peaks: computePeaks(buffer),
      duration: buffer.duration,
      sampleRate: buffer.sampleRate,
      channels: buffer.numberOfChannels,
    };
  } finally {
    void ctx.close().catch(() => undefined);
  }
}

function hasEdits(edits: AudioEditState, duration: number): boolean {
  const start = Math.max(0, edits.trimStart);
  const end = effectiveTrimEnd(edits, duration);
  return (
    start > 0.0001 ||
    end < duration - 0.0001 ||
    edits.cuts.length > 0 ||
    Math.abs(edits.gainDb) > 0.0001 ||
    Math.abs(edits.eqLowDb) > 0.0001 ||
    Math.abs(edits.eqMidDb) > 0.0001 ||
    Math.abs(edits.eqHighDb) > 0.0001 ||
    edits.normalize
  );
}

function createBuffer(channels: number, length: number, sampleRate: number): AudioBuffer {
  if (typeof AudioBuffer !== "undefined") {
    try {
      return new AudioBuffer({ length, numberOfChannels: channels, sampleRate });
    } catch {
      /* fall through */
    }
  }
  const ctx = new (audioContextCtor())();
  try {
    return ctx.createBuffer(channels, length, sampleRate);
  } finally {
    void ctx.close().catch(() => undefined);
  }
}

async function applyEqualizer(
  buffer: AudioBuffer,
  edits: AudioEditState
): Promise<AudioBuffer> {
  if (
    Math.abs(edits.eqLowDb) <= 0.0001 &&
    Math.abs(edits.eqMidDb) <= 0.0001 &&
    Math.abs(edits.eqHighDb) <= 0.0001
  ) {
    return buffer;
  }
  const OfflineCtor =
    window.OfflineAudioContext ||
    (window as unknown as { webkitOfflineAudioContext?: typeof OfflineAudioContext })
      .webkitOfflineAudioContext;
  if (!OfflineCtor) return buffer;
  const offline = new OfflineCtor(
    buffer.numberOfChannels,
    buffer.length,
    buffer.sampleRate
  );
  const source = offline.createBufferSource();
  source.buffer = buffer;
  let node: AudioNode = source;
  if (Math.abs(edits.eqLowDb) > 0.0001) {
    const low = offline.createBiquadFilter();
    low.type = "lowshelf";
    low.frequency.value = 100;
    low.gain.value = edits.eqLowDb;
    node.connect(low);
    node = low;
  }
  if (Math.abs(edits.eqMidDb) > 0.0001) {
    const mid = offline.createBiquadFilter();
    mid.type = "peaking";
    mid.frequency.value = 1000;
    mid.Q.value = 1;
    mid.gain.value = edits.eqMidDb;
    node.connect(mid);
    node = mid;
  }
  if (Math.abs(edits.eqHighDb) > 0.0001) {
    const high = offline.createBiquadFilter();
    high.type = "highshelf";
    high.frequency.value = 8000;
    high.gain.value = edits.eqHighDb;
    node.connect(high);
    node = high;
  }
  node.connect(offline.destination);
  source.start();
  return offline.startRendering();
}

function applyNormalize(buffer: AudioBuffer): void {
  const channels = buffer.numberOfChannels;
  let sumSquares = 0;
  let peak = 0;
  let count = 0;
  for (let channel = 0; channel < channels; channel += 1) {
    const data = buffer.getChannelData(channel);
    for (let index = 0; index < data.length; index += 1) {
      const value = data[index];
      sumSquares += value * value;
      const abs = Math.abs(value);
      if (abs > peak) peak = abs;
      count += 1;
    }
  }
  if (count === 0 || peak <= 0) return;
  const rms = Math.sqrt(sumSquares / count);
  if (rms <= 0) return;
  const targetRms = 10 ** (-16 / 20);
  const peakLimit = 10 ** (-1.5 / 20);
  let gain = targetRms / rms;
  if (peak * gain > peakLimit) gain = peakLimit / peak;
  for (let channel = 0; channel < channels; channel += 1) {
    const data = buffer.getChannelData(channel);
    for (let index = 0; index < data.length; index += 1) {
      data[index] *= gain;
    }
  }
}

export async function renderEditedBuffer(
  original: AudioBuffer,
  edits: AudioEditState
): Promise<AudioBuffer> {
  const duration = original.duration;
  if (!hasEdits(edits, duration)) return original;
  const intervals = keepIntervals(edits, duration);
  const sampleRate = original.sampleRate;
  const channels = original.numberOfChannels;
  const totalSamples = Math.max(
    1,
    Math.round(intervals.reduce((sum, range) => sum + (range.end - range.start), 0) * sampleRate)
  );
  const output = createBuffer(channels, totalSamples, sampleRate);
  let writeOffset = 0;
  for (const range of intervals) {
    const startSample = Math.max(0, Math.floor(range.start * sampleRate));
    const endSample = Math.min(original.length, Math.ceil(range.end * sampleRate));
    const length = Math.max(0, endSample - startSample);
    if (length <= 0) continue;
    const available = Math.min(length, totalSamples - writeOffset);
    if (available <= 0) break;
    for (let channel = 0; channel < channels; channel += 1) {
      const source = original.getChannelData(channel).subarray(startSample, startSample + available);
      output.getChannelData(channel).set(source, writeOffset);
    }
    writeOffset += available;
  }
  if (Math.abs(edits.gainDb) > 0.0001) {
    const gain = 10 ** (edits.gainDb / 20);
    for (let channel = 0; channel < channels; channel += 1) {
      const data = output.getChannelData(channel);
      for (let index = 0; index < data.length; index += 1) data[index] *= gain;
    }
  }
  let result = await applyEqualizer(output, edits);
  if (edits.normalize) {
    applyNormalize(result);
  }
  return result;
}
