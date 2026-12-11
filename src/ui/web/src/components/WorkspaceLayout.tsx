import { useEffect, useState, type ReactNode } from "react";
import { useWorkspace, readStorage, writeStorage, SIDEBAR_KEY } from "../state/store";
import { Topbar } from "./Topbar";
import { Sidebar } from "./Sidebar";
import { HistoryDrawer } from "./HistoryDrawer";
import { Toasts } from "./Toasts";
import { Lightbox } from "./ImageViewer";

/** Full workspace chrome: topbar + collapsible sidebar + tool canvas. */
export function WorkspaceLayout({ children }: { children: ReactNode }) {
  const { loadingConfig, configError, toolId } = useWorkspace();
  const [collapsed, setCollapsed] = useState(() => readStorage(SIDEBAR_KEY) === "1");
  const [mobileOpen, setMobileOpen] = useState(false);

  // Close the mobile drawer when resizing up.
  useEffect(() => {
    const onResize = () => {
      if (window.innerWidth > 980) setMobileOpen(false);
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const toggleCollapsed = () => {
    setCollapsed((value) => {
      writeStorage(SIDEBAR_KEY, value ? "0" : "1");
      return !value;
    });
  };

  // Hamburger in Topbar toggles the mobile drawer via custom event to keep it simple.
  useEffect(() => {
    const handler = () => setMobileOpen((value) => !value);
    window.addEventListener("aigametools:toggle-sidebar", handler);
    return () => window.removeEventListener("aigametools:toggle-sidebar", handler);
  }, []);

  return (
    <div className="app-shell">
      <Topbar />
      <div className={`workspace${collapsed ? " sidebar-collapsed" : ""}`}>
        <Sidebar
          collapsed={collapsed}
          onToggleCollapsed={toggleCollapsed}
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
        />
        <main className="canvas" key={toolId || "boot"}>
          {loadingConfig && (
            <div className="empty-state" style={{ marginTop: "25vh" }}>
              <span className="spinner large" style={{ color: "var(--accent-2)" }} />
              <p className="muted">Carregando workspace…</p>
            </div>
          )}
          {configError && (
            <div className="error-banner" style={{ maxWidth: 520, margin: "20vh auto 0" }}>
              Falha ao carregar ferramentas: {configError}
            </div>
          )}
          {!loadingConfig && !configError && children}
        </main>
      </div>
      <HistoryDrawer />
      <Toasts />
      <Lightbox />
    </div>
  );
}

export function toggleMobileSidebar() {
  window.dispatchEvent(new Event("aigametools:toggle-sidebar"));
}
