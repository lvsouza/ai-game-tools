import { useEffect, useRef } from "react";
import { ArrowUpCircle, Download, ExternalLink, Terminal, X } from "lucide-react";
import { formatDateTime } from "../api/client";
import { useWorkspace } from "../state/store";
import type { UpdateInfo } from "../types";

interface UpdateModalProps {
  info: UpdateInfo;
  onClose: () => void;
}

export function UpdateModal({ info, onClose }: UpdateModalProps) {
  const { t } = useWorkspace();
  const closeRef = useRef<HTMLButtonElement | null>(null);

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
  const releaseMeta = [
    info.release_name,
    info.published_at
      ? t("Released {date}", { date: formatDateTime(info.published_at) })
      : null,
  ]
    .filter(Boolean)
    .join(" · ");

  const appImageCommands = [
    "sha256sum -c AIGameTools-x86_64.AppImage.sha256",
    "chmod +x AIGameTools-x86_64.AppImage",
    "./AIGameTools-x86_64.AppImage setup",
  ].join("\n");

  const containerCommands = [
    `docker pull ghcr.io/lvsouza/ai-game-tools:${imageTag}`,
    "# recreate the container with the same aigametools-data volume",
  ].join("\n");

  return (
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

          <section className="update-section">
            <h3>
              <Download size={14} /> {t("AppImage / CLI (recommended)")}
            </h3>
            <p>
              {t(
                "Download the new AppImage and checksum from the release page, verify it, then run setup again:"
              )}
            </p>
            <pre className="update-code">
              <code>{appImageCommands}</code>
            </pre>
            <p className="update-note">
              {t(
                "This updates the CLI and pulls the container image matching the new version. Your data, workspace and installed tools are preserved."
              )}
            </p>
          </section>

          <section className="update-section">
            <h3>
              <Terminal size={14} /> {t("Container only")}
            </h3>
            <p>
              {t(
                "If you run the container without the CLI, pull the new image and recreate the container with the same volume:"
              )}
            </p>
            <pre className="update-code">
              <code>{containerCommands}</code>
            </pre>
          </section>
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
}
