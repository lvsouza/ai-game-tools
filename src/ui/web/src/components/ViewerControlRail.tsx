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
