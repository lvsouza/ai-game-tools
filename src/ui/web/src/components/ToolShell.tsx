import type { ReactNode } from "react";

interface FormSectionProps {
  title?: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function FormSection({
  title,
  description,
  action,
  children,
  className,
}: FormSectionProps) {
  return (
    <section className={`form-section${className ? ` ${className}` : ""}`}>
      {(title || action) && (
        <div className="form-section-head">
          <div className="form-section-titles">
            {title && <span className="section-title">{title}</span>}
            {description && <p className="form-section-description">{description}</p>}
          </div>
          {action && <div className="form-section-action">{action}</div>}
        </div>
      )}
      <div className="form-section-body">{children}</div>
    </section>
  );
}

interface FormPairProps {
  children: ReactNode;
  className?: string;
}

export function FormPair({ children, className }: FormPairProps) {
  return <div className={`field-pair${className ? ` ${className}` : ""}`}>{children}</div>;
}

interface FormActionsProps {
  children: ReactNode;
  className?: string;
}

export function FormActions({ children, className }: FormActionsProps) {
  return <div className={`form-actions${className ? ` ${className}` : ""}`}>{children}</div>;
}
