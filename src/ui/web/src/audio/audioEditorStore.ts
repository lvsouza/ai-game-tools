import {
  defaultAudioEdits,
  newCutId,
  type AudioEditChoice,
  type AudioEditState,
  type AudioEditorSnapshot,
  type AudioEditorSource,
} from "./types";

function emptySnapshot(): AudioEditorSnapshot {
  return {
    open: false,
    source: null,
    edits: defaultAudioEdits(),
    duration: 0,
    sampleRate: 0,
    channels: 0,
    submitting: false,
    pendingChoice: null,
  };
}

class AudioEditorStore {
  private snapshot: AudioEditorSnapshot = emptySnapshot();
  private listeners = new Set<() => void>();

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  getSnapshot = (): AudioEditorSnapshot => this.snapshot;

  private set(patch: Partial<AudioEditorSnapshot>): void {
    this.snapshot = { ...this.snapshot, ...patch };
    for (const listener of this.listeners) listener();
  }

  openEditor(source: AudioEditorSource, edits?: AudioEditState): void {
    this.set({
      open: true,
      source,
      edits: edits ? { ...edits, cuts: edits.cuts.map((cut) => ({ ...cut })) } : defaultAudioEdits(),
      duration: 0,
      sampleRate: 0,
      channels: 0,
      submitting: false,
    });
  }

  closeEditor(): void {
    if (!this.snapshot.open && !this.snapshot.source) return;
    this.set({
      open: false,
      source: null,
      edits: defaultAudioEdits(),
      duration: 0,
      sampleRate: 0,
      channels: 0,
      submitting: false,
    });
  }

  updateEdits(patch: Partial<AudioEditState>): void {
    this.set({ edits: { ...this.snapshot.edits, ...patch } });
  }

  addCut(start: number, end: number): string | null {
    const from = Math.max(0, Math.min(start, end));
    const to = Math.max(0, Math.max(start, end));
    if (to - from < 0.01) return null;
    const id = newCutId();
    const cuts = [...this.snapshot.edits.cuts, { id, start: from, end: to }].sort(
      (a, b) => a.start - b.start
    );
    this.set({ edits: { ...this.snapshot.edits, cuts } });
    return id;
  }

  updateCut(id: string, patch: Partial<Pick<{ start: number; end: number }, "start" | "end">>): void {
    let changed = false;
    const cuts = this.snapshot.edits.cuts
      .map((cut) => {
        if (cut.id !== id) return cut;
        const nextStart = patch.start !== undefined ? Math.max(0, patch.start) : cut.start;
        const nextEnd = patch.end !== undefined ? Math.max(0, patch.end) : cut.end;
        if (nextStart === cut.start && nextEnd === cut.end) return cut;
        changed = true;
        return {
          ...cut,
          start: Math.min(nextStart, nextEnd),
          end: Math.max(nextStart, nextEnd),
        };
      })
      .sort((a, b) => a.start - b.start);
    if (!changed) return;
    this.set({ edits: { ...this.snapshot.edits, cuts } });
  }

  removeCut(id: string): void {
    this.set({
      edits: {
        ...this.snapshot.edits,
        cuts: this.snapshot.edits.cuts.filter((cut) => cut.id !== id),
      },
    });
  }

  resetEdits(): void {
    this.set({
      edits: { ...defaultAudioEdits(), format: this.snapshot.edits.format },
    });
  }

  setAudioInfo(duration: number, sampleRate: number, channels: number): void {
    this.set({ duration, sampleRate, channels });
  }

  setSubmitting(submitting: boolean): void {
    this.set({ submitting });
  }

  setPendingChoice(choice: AudioEditChoice | null): void {
    this.set({ pendingChoice: choice });
  }
}

export const audioEditorStore = new AudioEditorStore();
