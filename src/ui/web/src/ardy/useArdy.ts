import { useSyncExternalStore } from "react";
import { ardyStore } from "./ardyStore";
import type { ArdySnapshot } from "./types";

export function useArdyStore(): ArdySnapshot {
  return useSyncExternalStore(ardyStore.subscribe, ardyStore.getSnapshot, ardyStore.getSnapshot);
}
