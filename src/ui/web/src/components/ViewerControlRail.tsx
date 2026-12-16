import type { ReactNode } from "react";

interface ViewerControlRailProps {
  children: ReactNode;
}

export function ViewerControlRail({ children }: ViewerControlRailProps) {
  return <div className="viewer-control-rail">{children}</div>;
}

interface RailButtonProps {
  title: string;
  children: ReactNode;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
}

export function RailButton({
  title,
  children,
  active,
  disabled,
  onClick,
}: RailButtonProps) {
  return (
    <button
      type="button"
      className={`viewer-rail-btn${active ? " active" : ""}`}
      title={title}
      aria-label={title}
      aria-pressed={active}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

export function RailDivider() {
  return <span className="rail-divider" aria-hidden="true" />;
}

export function RailGlyph({ children }: { children: ReactNode }) {
  return <span className="rail-glyph">{children}</span>;
}

export function IconGrid() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M3 9h18M3 15h18M9 3v18M15 3v18" />
      <rect x="3" y="3" width="18" height="18" rx="2" />
    </svg>
  );
}

export function IconSun() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

export function IconCompare() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M12 4v16M8 9l-2 3 2 3M16 9l2 3-2 3" />
    </svg>
  );
}

export function IconFrame() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
      <rect x="8" y="8" width="8" height="8" rx="1" />
    </svg>
  );
}
