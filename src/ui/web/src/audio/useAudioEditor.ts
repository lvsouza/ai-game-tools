import { useSyncExternalStore } from "react";
import { audioEditorStore } from "./audioEditorStore";
import type { AudioEditorSnapshot } from "./types";

export function useAudioEditor(): AudioEditorSnapshot {
  return useSyncExternalStore(
    audioEditorStore.subscribe,
    audioEditorStore.getSnapshot,
    audioEditorStore.getSnapshot
  );
}
