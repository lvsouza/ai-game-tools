import type { ReactNode } from "react";

interface SceneToolbarProps {
  children: ReactNode;
  className?: string;
}

export function SceneToolbar({ children, className }: SceneToolbarProps) {
  return (
    <div className={`scene-toolbar${className ? ` ${className}` : ""}`} role="toolbar">
      {children}
    </div>
  );
}

interface SceneToolGroupProps {
  label?: ReactNode;
  children: ReactNode;
}

export function SceneToolGroup({ label, children }: SceneToolGroupProps) {
  return (
    <div className="scene-toolbar-group">
      {label && <span>{label}</span>}
      <div className="scene-toolbar-buttons">{children}</div>
    </div>
  );
}

interface SceneToolButtonProps {
  children: ReactNode;
  text?: ReactNode;
  title: string;
  active?: boolean;
  disabled?: boolean;
  pressed?: boolean;
  onClick: () => void;
}

export function SceneToolButton({
  children,
  text,
  title,
  active,
  disabled,
  pressed,
  onClick,
}: SceneToolButtonProps) {
  return (
    <button
      type="button"
      className={`scene-tool-btn${active ? " active" : ""}${text ? " with-text" : ""}`}
      title={title}
      aria-label={text ? undefined : title}
      aria-pressed={pressed ?? active}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
      {text && <span>{text}</span>}
    </button>
  );
}
