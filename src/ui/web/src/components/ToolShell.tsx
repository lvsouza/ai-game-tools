import type { ReactNode } from "react";

interface SettingsCardProps {
  title?: string;
  children: ReactNode;
  cols?: 1 | 2;
}

/** Card grouping primary configuration controls. */
export function SettingsCard({ title, children, cols }: SettingsCardProps) {
  return (
    <section className="settings-card">
      {title && <span className="section-title">{title}</span>}
      {cols === 2 ? <div className="field-row">{children}</div> : children}
    </section>
  );
}
