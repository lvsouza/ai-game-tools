import { useSyncExternalStore } from "react";
import { manualRigEngine, type RigState } from "./rigEngine";

export function useManualRigState(): RigState {
  return useSyncExternalStore(
    manualRigEngine.subscribe,
    manualRigEngine.getState,
    manualRigEngine.getState
  );
}
