import { useSyncExternalStore } from "react";
import { animationEngine, type AnimationState } from "./engine";

/** Estado reativo do motor de animação (compartilhado entre painel e viewport). */
export function useAnimationState(): AnimationState {
  return useSyncExternalStore(
    animationEngine.subscribe,
    animationEngine.getState,
    animationEngine.getState
  );
}
