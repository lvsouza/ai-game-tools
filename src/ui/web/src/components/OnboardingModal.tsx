import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { X } from "lucide-react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import type { HealthInfo, SystemMetrics } from "../types";
import {
  buildRequirementSources,
  sharedUsageFor,
  sourceInstalled,
} from "../utils/dependencies";
import { HardwareStep } from "./onboarding/HardwareStep";
import { ReadyStep } from "./onboarding/ReadyStep";
import { ToolsStep } from "./onboarding/ToolsStep";
import { WelcomeStep } from "./onboarding/WelcomeStep";
import { buildMachineProfile } from "./onboarding/hardware";

const STEPS = ["welcome", "hardware", "tools", "ready"] as const;

/**
 * First-run onboarding: language, hardware check and tool downloads in four
 * slides. Completion is persisted in the server ui-state.
 */
export function OnboardingModal() {
  const { onboardingOpen, completeOnboarding, config, dependencies, t } =
    useWorkspace();
  const [step, setStep] = useState(0);
  const shellRef = useRef<HTMLDivElement | null>(null);
  const primaryRef = useRef<HTMLButtonElement | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [hwLoading, setHwLoading] = useState(false);
  const [hwError, setHwError] = useState<string | null>(null);

  useLayoutEffect(() => {
    if (onboardingOpen) setStep(0);
  }, [onboardingOpen]);

  useEffect(() => {
    if (!onboardingOpen) return;
    let alive = true;
    setHwLoading(true);
    setHwError(null);
    Promise.all([
      api.getHealth().catch(() => null),
      api.getSystemMetrics().catch(() => null),
    ])
      .then(([nextHealth, nextMetrics]) => {
        if (!alive) return;
        setHealth(nextHealth);
        setMetrics(nextMetrics);
        if (!nextHealth && !nextMetrics) {
          setHwError(t("Could not read the hardware information."));
        }
      })
      .finally(() => {
        if (alive) setHwLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [onboardingOpen, t]);

  const finish = useCallback(() => completeOnboarding(), [completeOnboarding]);

  useEffect(() => {
    if (!onboardingOpen) return;
    const previousOverflow = document.body.style.overflow;
    const previousFocus = document.activeElement as HTMLElement | null;
    document.body.style.overflow = "hidden";
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        finish();
        return;
      }
      if (event.key !== "Tab") return;
      const nodes = shellRef.current?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      );
      const list = Array.from(nodes || []).filter((el) => el.offsetParent !== null);
      if (!list.length) return;
      const first = list[0];
      const last = list[list.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKey);
      previousFocus?.focus?.();
    };
  }, [onboardingOpen, finish]);

  useEffect(() => {
    if (onboardingOpen) primaryRef.current?.focus();
  }, [onboardingOpen, step]);

  const profile = useMemo(
    () => buildMachineProfile(health, metrics),
    [health, metrics]
  );
  const sources = useMemo(
    () => buildRequirementSources(config, dependencies?.tools || [], t),
    [config, dependencies, t]
  );
  const sourcesById = useMemo(
    () => new Map(sources.map((source) => [source.id, source])),
    [sources]
  );
  const sharedUsage = useMemo(() => sharedUsageFor(sources), [sources]);
  const toolsById = useMemo(() => config?.tools || {}, [config]);
  const toolCount = useMemo(
    () => Object.values(toolsById).filter((tool) => !tool.ui?.hidden).length,
    [toolsById]
  );
  const installedCount = sources.filter(sourceInstalled).length;
  const activeCount = [...(dependencies?.operations || []), ...(dependencies?.queue || [])]
    .filter((op) => op.kind === "install").length;

  if (!onboardingOpen || !config) return null;

  const next = () => {
    if (step < STEPS.length - 1) setStep(step + 1);
    else finish();
  };
  const back = () => setStep((current) => Math.max(0, current - 1));
  const primaryLabel =
    step === 0
      ? t("Get started")
      : step === STEPS.length - 1
        ? t("Enter workspace")
        : t("Continue");

  return (
    <div className="modal-backdrop onboarding-backdrop" role="presentation">
      <div
        className="onboarding-shell"
        role="dialog"
        aria-modal="true"
        aria-label={t("Onboarding")}
        ref={shellRef}
      >
        <div className="onboarding-main">
          <div className="onboarding-topline">
            <span className="onboarding-count">
              {t("Step {current} of {total}", {
                current: step + 1,
                total: STEPS.length,
              })}
            </span>
            <button
              type="button"
              className="icon-btn onboarding-close"
              onClick={finish}
              aria-label={t("Close onboarding")}
              title={t("Close onboarding")}
            >
              <X size={16} />
            </button>
          </div>

          <div className="onboarding-content" key={step}>
            {step === 0 && <WelcomeStep toolCount={toolCount} />}
            {step === 1 && (
              <HardwareStep
                profile={profile}
                metrics={metrics}
                loading={hwLoading}
                error={hwError}
                types={config.types || []}
                toolsById={toolsById}
                sourcesById={sourcesById}
              />
            )}
            {step === 2 && (
              <ToolsStep
                types={config.types || []}
                toolsById={toolsById}
                sourcesById={sourcesById}
                sharedUsage={sharedUsage}
                profile={profile}
              />
            )}
            {step === 3 && (
              <ReadyStep
                installedCount={installedCount}
                activeCount={activeCount}
                diskFree={profile.diskFree}
              />
            )}
          </div>

          <footer className="onboarding-footer">
            <div className="onboarding-footer-left">
              {step < STEPS.length - 1 && (
                <button type="button" className="btn ghost small" onClick={finish}>
                  {t("Skip")}
                </button>
              )}
            </div>
            <div className="onboarding-dots" aria-hidden="true">
              {STEPS.map((id, index) => (
                <span
                  key={id}
                  className={index === step ? "active" : index < step ? "done" : ""}
                />
              ))}
            </div>
            <div className="onboarding-footer-right">
              {step > 0 && (
                <button type="button" className="btn ghost" onClick={back}>
                  {t("Back")}
                </button>
              )}
              <button
                type="button"
                className="btn primary"
                onClick={next}
                ref={primaryRef}
              >
                {primaryLabel}
              </button>
            </div>
          </footer>
        </div>
      </div>
    </div>
  );
}
