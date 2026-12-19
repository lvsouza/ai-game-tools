import { useState, type ReactNode } from "react";
import { useWorkspace } from "../state/store";
import { IconChevronRight } from "./icons";

interface InfoTipProps {
  text: string;
}

export function InfoTip({ text }: InfoTipProps) {
  const { t } = useWorkspace();
  const [open, setOpen] = useState(false);
  return (
    <span className="info-tip-wrap">
      <button
        type="button"
        className="info-tip"
        aria-label={t("Information: {text}", { text })}
        aria-expanded={open}
        title={text}
        onClick={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setOpen((current) => !current);
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
        }}
      >
        <svg
          width="13"
          height="13"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <circle cx="12" cy="12" r="10" />
          <path d="M12 16v-4" />
          <path d="M12 8h.01" />
        </svg>
      </button>
      {open && (
        <span className="field-tip-popover" role="tooltip">
          {text}
        </span>
      )}
    </span>
  );
}

interface FormFieldProps {
  id?: string;
  htmlFor?: string | false;
  label?: ReactNode;
  required?: boolean;
  optional?: boolean;
  hint?: ReactNode;
  tooltip?: string;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}

export function FormField({
  id,
  htmlFor,
  label,
  required,
  optional,
  hint,
  tooltip,
  action,
  className,
  children,
}: FormFieldProps) {
  const { t } = useWorkspace();
  const labelContent = (
    <>
      {label}
      {required && <span className="req">*</span>}
      {optional && <span className="field-optional">{t("optional")}</span>}
    </>
  );

  return (
    <div className={`field${className ? ` ${className}` : ""}`}>
      {label && (
        <div className="field-head">
          <div className="field-label-line">
            {htmlFor === false ? (
              <span className="field-label">{labelContent}</span>
            ) : (
              <label htmlFor={htmlFor ?? id}>{labelContent}</label>
            )}
            {tooltip && <InfoTip text={tooltip} />}
          </div>
          {action && <div className="field-action">{action}</div>}
        </div>
      )}
      <div className="field-control">{children}</div>
      {hint && <p className="field-hint">{hint}</p>}
    </div>
  );
}

export interface SegmentOption<T extends string> {
  value: T;
  label: ReactNode;
  title?: string;
  disabled?: boolean;
}

interface SegmentedControlProps<T extends string> {
  options: readonly SegmentOption<T>[];
  value: T | "";
  onChange: (value: T) => void;
  disabled?: boolean;
  ariaLabel?: string;
  className?: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  disabled,
  ariaLabel,
  className,
}: SegmentedControlProps<T>) {
  return (
    <div
      className={`segmented${className ? ` ${className}` : ""}`}
      role="group"
      aria-label={ariaLabel}
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className={value === option.value ? "active" : ""}
          aria-pressed={value === option.value}
          title={option.title}
          disabled={disabled || option.disabled}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

interface SliderControlProps {
  id?: string;
  min: number;
  max: number;
  step?: number;
  value: unknown;
  onChange: (value: number | string) => void;
  disabled?: boolean;
  placeholder?: string;
}

export function SliderControl({
  id,
  min,
  max,
  step = 1,
  value,
  onChange,
  disabled,
  placeholder,
}: SliderControlProps) {
  const { t } = useWorkspace();
  const numeric =
    typeof value === "number"
      ? Number.isFinite(value)
        ? value
        : undefined
      : typeof value === "string" && value !== ""
        ? Number(value)
        : undefined;
  const safeNumeric = numeric !== undefined && Number.isFinite(numeric) ? numeric : undefined;

  return (
    <div className="slider-control">
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={safeNumeric ?? min}
        disabled={disabled}
        onChange={(event) => onChange(Number(event.target.value))}
      />
      <input
        className="slider-number"
        type="number"
        min={min}
        max={max}
        step={step}
        value={safeNumeric ?? ""}
        placeholder={placeholder ?? "auto"}
        disabled={disabled}
        aria-label={t("Value")}
        onChange={(event) => {
          const raw = event.target.value;
          onChange(raw === "" ? "" : Number(raw));
        }}
      />
    </div>
  );
}

interface SwitchControlProps {
  id?: string;
  label: ReactNode;
  description?: ReactNode;
  tooltip?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}

export function SwitchControl({
  id,
  label,
  description,
  tooltip,
  checked,
  onChange,
  disabled,
}: SwitchControlProps) {
  return (
    <label className="switch field-switch-row">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="track" />
      <span className="switch-text">
        <span className="switch-title">
          {label}
          {tooltip && <InfoTip text={tooltip} />}
        </span>
        {description && <span className="switch-help">{description}</span>}
      </span>
    </label>
  );
}

export interface TabItem<T extends string> {
  id: T;
  label: ReactNode;
}

interface TabsProps<T extends string> {
  tabs: TabItem<T>[];
  value: T;
  onChange: (id: T) => void;
  ariaLabel?: string;
  className?: string;
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  ariaLabel,
  className,
}: TabsProps<T>) {
  return (
    <div
      className={`form-tabs${className ? ` ${className}` : ""}`}
      role="tablist"
      aria-label={ariaLabel}
    >
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={value === tab.id}
          className={value === tab.id ? "active" : ""}
          onClick={() => onChange(tab.id)}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

interface DisclosureSectionProps {
  title: ReactNode;
  badge?: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
  className?: string;
}

export function DisclosureSection({
  title,
  badge,
  children,
  defaultOpen = false,
  className,
}: DisclosureSectionProps) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section
      className={`form-section disclosure${className ? ` ${className}` : ""}`}
      data-open={open}
    >
      <button
        type="button"
        className="disclosure-summary"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      >
        <IconChevronRight size={14} className="chevron" />
        <span>{title}</span>
        {badge}
      </button>
      {open && <div className="disclosure-body">{children}</div>}
    </section>
  );
}
