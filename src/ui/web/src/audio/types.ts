import type { Artifact, JobSnapshot } from "../types";

export type AudioFormat = "wav" | "mp3" | "flac" | "ogg";

export interface AudioCut {
  id: string;
  start: number;
  end: number;
}

export interface AudioEditState {
  trimStart: number;
  /** 0 means "until the end of the audio". */
  trimEnd: number;
  cuts: AudioCut[];
  gainDb: number;
  eqLowDb: number;
  eqMidDb: number;
  eqHighDb: number;
  normalize: boolean;
  format: AudioFormat;
}

export interface AudioEditorSource {
  path: string;
  name: string;
  size: number;
  url: string;
  jobId?: string;
  artifactName?: string;
}

export interface AudioEditChoice {
  artifact: Artifact;
  jobId: string;
  job: JobSnapshot;
}

export interface AudioEditorSnapshot {
  open: boolean;
  source: AudioEditorSource | null;
  edits: AudioEditState;
  duration: number;
  sampleRate: number;
  channels: number;
  submitting: boolean;
  pendingChoice: AudioEditChoice | null;
}

export const AUDIO_FORMATS: AudioFormat[] = ["wav", "mp3", "flac", "ogg"];

export function defaultAudioEdits(): AudioEditState {
  return {
    trimStart: 0,
    trimEnd: 0,
    cuts: [],
    gainDb: 0,
    eqLowDb: 0,
    eqMidDb: 0,
    eqHighDb: 0,
    normalize: false,
    format: "wav",
  };
}

let cutSeq = 0;
export function newCutId(): string {
  cutSeq += 1;
  return `cut-${Date.now().toString(36)}-${cutSeq.toString(36)}`;
}

function numberValue(value: unknown, fallback = 0): number {
  if (value === undefined || value === null || value === "") return fallback;
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : fallback;
}

function parseCuts(raw: unknown): AudioCut[] {
  let data: unknown = raw;
  if (typeof raw === "string") {
    if (!raw.trim()) return [];
    try {
      data = JSON.parse(raw);
    } catch {
      return [];
    }
  }
  if (!Array.isArray(data)) return [];
  const cuts: AudioCut[] = [];
  for (const item of data) {
    if (item && typeof item === "object" && !Array.isArray(item)) {
      const record = item as Record<string, unknown>;
      const start = Math.max(0, numberValue(record.start));
      const end = Math.max(0, numberValue(record.end));
      if (end > start) cuts.push({ id: newCutId(), start, end });
    } else if (Array.isArray(item) && item.length >= 2) {
      const start = Math.max(0, numberValue(item[0]));
      const end = Math.max(0, numberValue(item[1]));
      if (end > start) cuts.push({ id: newCutId(), start, end });
    }
  }
  cuts.sort((a, b) => a.start - b.start);
  return cuts;
}

export function editsFromJobValues(values: Record<string, unknown> | null | undefined): AudioEditState {
  const raw = values || {};
  const formatRaw = String(raw.format || "wav").toLowerCase();
  const format: AudioFormat = AUDIO_FORMATS.includes(formatRaw as AudioFormat)
    ? (formatRaw as AudioFormat)
    : "wav";
  return {
    trimStart: Math.max(0, numberValue(raw.trim_start)),
    trimEnd: Math.max(0, numberValue(raw.trim_end)),
    cuts: parseCuts(raw.cuts),
    gainDb: Math.max(-24, Math.min(12, numberValue(raw.gain_db))),
    eqLowDb: Math.max(-12, Math.min(12, numberValue(raw.eq_low_db))),
    eqMidDb: Math.max(-12, Math.min(12, numberValue(raw.eq_mid_db))),
    eqHighDb: Math.max(-12, Math.min(12, numberValue(raw.eq_high_db))),
    normalize: raw.normalize === true,
    format,
  };
}

export function serializeCuts(cuts: AudioCut[]): string {
  return JSON.stringify(
    [...cuts]
      .sort((a, b) => a.start - b.start)
      .map((cut) => ({ start: Number(cut.start.toFixed(4)), end: Number(cut.end.toFixed(4)) }))
  );
}
