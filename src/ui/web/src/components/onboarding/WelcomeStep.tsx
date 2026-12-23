import { CloudOff, Layers, MonitorSmartphone } from "lucide-react";
import { LOCALES } from "../../i18n";
import { useWorkspace } from "../../state/store";

/** First slide: the project pitch plus the language picker. */
export function WelcomeStep({ toolCount }: { toolCount: number }) {
  const { locale, setLocale, suggestedLocale, t } = useWorkspace();

  return (
    <div className="onboarding-slide welcome-step">
      <div className="welcome-hero" aria-hidden="true">
        <span className="welcome-glow" />
        <span className="welcome-ring welcome-ring-1" />
        <span className="welcome-ring welcome-ring-2" />
        <span className="welcome-mark">AI</span>
      </div>

      <h1 className="onboarding-title">{t("Welcome to AIGameTools")}</h1>
      <p className="onboarding-lead">
        {t(
          "Your creative studio runs on your machine: speech, music, images, 3D and animation, with no cloud."
        )}
      </p>

      <div className="welcome-highlights">
        <div className="welcome-highlight">
          <CloudOff size={16} />
          <div>
            <b>{t("Everything runs locally")}</b>
            <span>{t("Models and results stay on this machine.")}</span>
          </div>
        </div>
        <div className="welcome-highlight">
          <Layers size={16} />
          <div>
            <b>{t("One workspace for every tool")}</b>
            <span>{t("{count} tools share the same queue, files and history.", { count: toolCount })}</span>
          </div>
        </div>
        <div className="welcome-highlight">
          <MonitorSmartphone size={16} />
          <div>
            <b>{t("Made for your hardware")}</b>
            <span>{t("The next step checks what your machine can run.")}</span>
          </div>
        </div>
      </div>

      <div className="welcome-language">
        <div className="welcome-language-head">
          <b>{t("Interface language")}</b>
          <span className="hint">
            {t("Choose the language you prefer. You can change it later in Settings → General.")}
          </span>
        </div>
        <div className="welcome-language-options">
          {LOCALES.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`welcome-lang${locale === item.id ? " active" : ""}`}
              aria-pressed={locale === item.id}
              onClick={() => setLocale(item.id)}
            >
              <span>{item.label}</span>
              {suggestedLocale === item.id && (
                <span className="welcome-lang-badge">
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
