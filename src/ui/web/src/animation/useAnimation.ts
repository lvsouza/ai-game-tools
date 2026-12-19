import { useSyncExternalStore } from "react";
import { animationEngine, type AnimationState } from "./engine";

/** Reactive state of the animation engine (shared between panel and viewport). */
export function useAnimationState(): AnimationState {
  return useSyncExternalStore(
    animationEngine.subscribe,
    animationEngine.getState,
    animationEngine.getState
  );
}
