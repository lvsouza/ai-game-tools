import { type ReactNode } from "react";
import { useWorkspace } from "../state/store";
import { Topbar } from "./Topbar";
import { ToolRail } from "./ToolRail";
import { ConfigPanel } from "./ConfigPanel";
import { AssetsPanel } from "./AssetsPanel";
import { Toasts } from "./Toasts";
import { Lightbox } from "./ImageViewer";
import { IconFile } from "./icons";

/**
 * Estrutura de estúdio (à la Tripo): topbar compacta, barra vertical de
 * ferramentas, painel de configuração, viewport central full-bleed e
 * biblioteca de assets à direita. Painéis recolhíveis liberam espaço para o
 * viewport; em telas pequenas o painel de assets vira drawer (via CSS).
 */
export function StudioLayout({ children }: { children: ReactNode }) {
  const { loadingConfig, configError, assetsOpen, toggleAssets, setAssetsTab } = useWorkspace();

  if (loadingConfig) {
    return (
      <div className="app-shell">
        <Topbar />
        <div className="studio-boot">
          <span className="spinner large" style={{ color: "var(--accent-2)" }} />
          <p className="muted">Carregando workspace…</p>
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
            <b>Falha ao carregar ferramentas:</b> {configError}
            <p className="muted" style={{ marginTop: 6 }}>
              Confira se o backend está rodando (padrão <code>:7860</code>) e recarregue a página.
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
        {!assetsOpen && (
          <button
            type="button"
            className="assets-reopen"
            onClick={() => {
              setAssetsTab("assets");
              toggleAssets();
            }}
            title="Abrir assets"
          >
            <IconFile size={15} />
          </button>
        )}
      </div>
      <Toasts />
      <Lightbox />
    </div>
  );
}
