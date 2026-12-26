import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowUpCircle, Download, ExternalLink, Terminal, X } from "lucide-react";
import { formatDateTime } from "../api/client";
import { useWorkspace } from "../state/store";
import type { UpdateInfo } from "../types";

interface UpdateModalProps {
  info: UpdateInfo;
  onClose: () => void;
}

type UpdateTab = "installer" | "docker";
type InstallerOs = "linux" | "macos" | "windows";

const OS_TABS: { id: InstallerOs; label: string }[] = [
  { id: "linux", label: "Linux" },
  { id: "macos", label: "macOS" },
  { id: "windows", label: "Windows" },
];

export function UpdateModal({ info, onClose }: UpdateModalProps) {
  const { t } = useWorkspace();
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const [tab, setTab] = useState<UpdateTab>("installer");
  const [os, setOs] = useState<InstallerOs>("linux");

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    const previousFocus = document.activeElement as HTMLElement | null;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previousOverflow;
      previousFocus?.focus?.();
    };
  }, [onClose]);

  const version = info.latest || "";
  const imageTag = version || "latest";
  const linuxAppImage = `aigametools-${version || "<version>"}-linux-x86_64.appimage`;
  const linuxDeb = `aigametools-${version || "<version>"}-linux-x86_64.deb`;
  const macPkg = `aigametools-${version || "<version>"}-macos-universal.pkg`;
  const windowsInstaller = `aigametools-${version || "<version>"}-windows-x86_64.exe`;
  const releaseMeta = [
    info.release_name,
    info.published_at
      ? t("Released {date}", { date: formatDateTime(info.published_at) })
      : null,
  ]
    .filter(Boolean)
    .join(" · ");

  const installerCommands: Record<InstallerOs, string> = {
    linux: [
      `sha256sum -c ${linuxAppImage}.sha256`,
      `chmod +x ${linuxAppImage}`,
      `./${linuxAppImage} update`,
      "",
      "# or install the .deb package",
      `sha256sum -c ${linuxDeb}.sha256`,
      `sudo apt install ./${linuxDeb}`,
      "aigametools update",
    ].join("\n"),
    macos: [
      `shasum -a 256 -c ${macPkg}.sha256`,
      `xattr -d com.apple.quarantine ${macPkg} 2>/dev/null || true`,
      `sudo installer -allowUntrusted -pkg ${macPkg} -target /`,
      "# open a new terminal, then:",
      "aigametools update",
    ].join("\n"),
    windows: [
      `Unblock-File .\\${windowsInstaller}`,
      `.\\${windowsInstaller}`,
      "# open a new terminal, then:",
      "aigametools update",
    ].join("\n"),
  };

  const containerCommands = [
    `docker pull ghcr.io/lvsouza/ai-game-tools:${imageTag}`,
    "docker rm -f aigametools",
    "docker run -d --name aigametools --restart unless-stopped \\",
    "  -p 127.0.0.1:7860:7860 \\",
    "  -v aigametools-data:/data \\",
    `  ghcr.io/lvsouza/ai-game-tools:${imageTag}`,
  ].join("\n");

  const modal = (
    <div
      className="modal-backdrop update-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="update-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="update-title"
      >
        <header className="update-head">
          <div className="update-head-main">
            <span className="update-head-icon" aria-hidden="true">
              <ArrowUpCircle size={20} />
            </span>
            <div>
              <h2 id="update-title">{t("Update available")}</h2>
              <p>{t("A newer version of AIGameTools is available.")}</p>
            </div>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="icon-btn"
            onClick={onClose}
            title={t("Close")}
            aria-label={t("Close")}
          >
            <X size={16} />
          </button>
        </header>

        <div className="update-body">
          <div className="update-versions">
            <div className="update-version">
              <span>{t("Current version")}</span>
              <b>{info.current}</b>
            </div>
            <span className="update-version-arrow" aria-hidden="true">
              →
            </span>
            <div className="update-version next">
              <span>{t("New version")}</span>
              <b>{version}</b>
            </div>
          </div>

          {releaseMeta && <p className="update-release-meta">{releaseMeta}</p>}

          <div className="update-links">
            <a
              className="btn subtle small"
              href={info.release_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              <ExternalLink size={13} /> {t("View release on GitHub")}
            </a>
            <a
              className="btn subtle small"
              href={info.releases_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              <ExternalLink size={13} /> {t("All releases on GitHub")}
            </a>
          </div>

          <div
            className="update-tabs"
            role="tablist"
            aria-label={t("Update instructions")}
          >
            <button
              type="button"
              role="tab"
              aria-selected={tab === "installer"}
              className={`update-tab${tab === "installer" ? " active" : ""}`}
              onClick={() => setTab("installer")}
            >
              <Download size={14} /> {t("Installer")}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "docker"}
              className={`update-tab${tab === "docker" ? " active" : ""}`}
              onClick={() => setTab("docker")}
            >
              <Terminal size={14} /> {t("Docker")}
            </button>
          </div>

          {tab === "installer" ? (
            <section
              className="update-section"
              role="tabpanel"
              aria-label={t("Installer")}
            >
              <p>
                {t(
                  "Download the new executable for your system from the release page, then run update. It refreshes the CLI on PATH and updates the matching container image while preserving data, workspace and installed tools."
                )}
              </p>
              <div
                className="update-os-tabs"
                role="tablist"
                aria-label={t("Operating system")}
              >
                {OS_TABS.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    role="tab"
                    aria-selected={os === item.id}
                    className={`update-os-tab${os === item.id ? " active" : ""}`}
                    onClick={() => setOs(item.id)}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
              <pre className="update-code">
                <code>{installerCommands[os]}</code>
              </pre>
              <p className="update-note">
                {t(
                  "Already installed? update also adds the bin directory to PATH for new shells and recreates the container. On a first install, run setup instead. Open a new terminal if the aigametools command is not found immediately."
                )}
              </p>
            </section>
          ) : (
            <section
              className="update-section"
              role="tabpanel"
              aria-label={t("Docker")}
            >
              <p>
                {t(
                  "If you run the container without the CLI, pull the new image and recreate the container with the same volume and device flags:"
                )}
              </p>
              <pre className="update-code">
                <code>{containerCommands}</code>
              </pre>
              <p className="update-note">
                {t(
                  "Keep your existing -v volume, -p port and GPU --device flags. With Compose, run docker compose pull && docker compose up -d --force-recreate in the installation directory."
                )}
              </p>
            </section>
          )}
        </div>

        <footer className="update-foot">
          <a
            className="btn ghost small"
            href={info.repo_url}
            target="_blank"
            rel="noopener noreferrer"
          >
            <ExternalLink size={13} /> {t("GitHub repository")}
          </a>
          <button type="button" className="btn primary small" onClick={onClose}>
            {t("Close")}
          </button>
        </footer>
      </div>
    </div>
  );

  return createPortal(modal, document.body);
}
