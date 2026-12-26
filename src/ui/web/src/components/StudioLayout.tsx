import { type ReactNode } from "react";
import { useWorkspace } from "../state/store";
import { Topbar } from "./Topbar";
import { ToolRail } from "./ToolRail";
import { ConfigPanel } from "./ConfigPanel";
import { AssetsPanel } from "./AssetsPanel";
import { Toasts } from "./Toasts";
import { Lightbox } from "./ImageViewer";
import { SettingsModal } from "./SettingsModal";
import { OnboardingModal } from "./OnboardingModal";
import { AudioEditChoiceModal } from "./audio/AudioEditChoiceModal";

/**
 * Studio structure (Tripo-style): compact topbar, vertical tool rail,
 * configuration panel, full-bleed central viewport and asset library on the
 * right. Collapsible panels free space for the viewport; on small screens the
 * asset panel becomes a drawer (via CSS).
 */
export function StudioLayout({ children }: { children: ReactNode }) {
  const { loadingConfig, configError, assetsOpen, t } = useWorkspace();

  if (loadingConfig) {
    return (
      <div className="app-shell">
        <Topbar />
        <div className="studio-boot">
          <span className="spinner large" style={{ color: "var(--accent-2)" }} />
          <p className="muted">{t("Loading workspace…")}</p>
        </div>
      </div>
    );
  }

  if (configError) {
    return (
      <div className="app-shell">
        <Topbar />
        <div className="studio-boot">
          <div className="error-banner" style={{ maxWidth: 560 }}>
            <b>{t("Failed to load tools:")}</b> {configError}
            <p className="muted" style={{ marginTop: 6 }}>
              {t("Check that the backend is running (default {port}) and reload the page.", {
                port: ":7860",
              })}
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Topbar />
      <div className="studio-body">
        <ToolRail />
        <ConfigPanel />
        <main className="viewport-host">{children}</main>
        {assetsOpen && <AssetsPanel />}
      </div>
      <SettingsModal />
      <OnboardingModal />
      <AudioEditChoiceModal />
      <Toasts />
      <Lightbox />
    </div>
  );
}
