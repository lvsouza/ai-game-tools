import { LOCALES, type Locale } from "../i18n";
import { useWorkspace } from "../state/store";

/** First-run language picker. English stays the default; pt-BR is offered. */
export function OnboardingModal() {
  const { onboardingOpen, setLocale, suggestedLocale, t } = useWorkspace();
  if (!onboardingOpen) return null;

  const choose = (locale: Locale) => setLocale(locale);

  return (
    <div className="modal-backdrop onboarding-backdrop" role="presentation">
      <div
        className="onboarding-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-title"
      >
        <div className="onboarding-mark" aria-hidden="true">
          AI
        </div>
        <h1 id="onboarding-title" className="onboarding-title">
          {t("Welcome to AIGameTools")}
          <span className="onboarding-title-alt">{t("Welcome to AIGameTools")}</span>
        </h1>
        <p className="onboarding-lead">
          {t("Choose the interface language. You can change it later in Settings → General.")}
        </p>
        <p className="onboarding-lead onboarding-lead-alt">
          {t("Choose the interface language. You can change it later in Settings → General.")}
        </p>
        <div className="onboarding-options">
          {LOCALES.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`onboarding-option${item.id === "en" ? " primary" : ""}`}
              onClick={() => choose(item.id)}
            >
              <span className="onboarding-option-label">{item.label}</span>
              {suggestedLocale === item.id && (
                <span className="onboarding-badge">
                  {t("Detected from your browser")}
                </span>
              )}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
