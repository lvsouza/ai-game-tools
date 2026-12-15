import { useEffect, useId, useRef, type ReactNode } from "react";
import type { ToolField } from "../types";
import { useWorkspace } from "../state/store";
import { IconChevronRight, IconDice } from "./icons";
import { UploadArea } from "./UploadArea";

/** Ícone de informação; o tooltip é renderizado pela linha (CSS) para não
 * vazar do painel nem ficar atrás das linhas seguintes. */
function InfoTip() {
  return (
    <span
      className="info-tip"
      tabIndex={0}
      role="note"
      aria-hidden={false}
    >
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="10" />
        <path d="M12 16v-4" />
        <path d="M12 8h.01" />
      </svg>
    </span>
  );
}

function FieldLabel({
  htmlFor,
  id,
  field,
  labelOverride,
  required,
  extra,
}: {
  htmlFor?: string;
  id: string;
  field: ToolField;
  labelOverride?: string;
  required?: boolean;
  extra?: ReactNode;
}) {
  return (
    <div className="field-label-row" data-tip={field.tooltip || undefined}>
      <label htmlFor={htmlFor ?? id}>
        <span>
          {labelOverride || field.label}
          {(required ?? field.required) && <span className="req">*</span>}
        </span>
        {field.tooltip && <InfoTip />}
      </label>
      {extra}
    </div>
  );
}

function Datalist({ id, values }: { id: string; values: string[] }) {
  return (
    <datalist id={id}>
      {values.map((value) => (
        <option key={value} value={value} />
      ))}
    </datalist>
  );
}

interface PromptEditorProps {
  field?: ToolField;
  label?: string;
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  minRows?: number;
  required?: boolean;
  counter?: boolean;
}

/** Large, workspace-integrated text editor for main prompts. */
export function PromptEditor({
  field,
  label,
  placeholder,
  value,
  onChange,
  minRows = 4,
  required,
  counter,
}: PromptEditorProps) {
  const id = useId();
  const { formLocked, formRestoring } = useWorkspace();
  const disabled = formLocked || formRestoring;
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const text = typeof value === "string" ? value : "";
  const showCounter = counter ?? ["prompt", "text", "lyrics", "negative"].includes(field?.name || "");

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 24), 340)}px`;
  }, [text]);

  return (
    <div className="field">
      {(label || field) && (
        <label htmlFor={id}>
          {label || field!.label}
          {(required ?? field?.required) && <span className="req">*</span>}
        </label>
      )}
      <div className="prompt-box">
        <textarea
          id={id}
          ref={ref}
          rows={minRows}
          placeholder={placeholder ?? field?.placeholder}
          value={text}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
          spellCheck={false}
        />
        {showCounter && <span className="prompt-count">{text.length} caracteres</span>}
      </div>
      {field?.help && <p className="hint">{field.help}</p>}
    </div>
  );
}

interface SliderFieldProps {
  field: ToolField;
  value: unknown;
  onChange: (value: unknown) => void;
  disabled?: boolean;
}

function SliderField({ field, value, onChange, disabled }: SliderFieldProps) {
  const min = field.min ?? 0;
  const max = field.max ?? 100;
  const step = field.step ?? 1;
  const numeric =
    typeof value === "number" ? value : typeof value === "string" && value !== "" ? Number(value) : undefined;

  return (
    <div className="slider-field">
      <div className="range-wrap">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={numeric ?? min}
          disabled={disabled}
          onChange={(event) => onChange(Number(event.target.value))}
        />
        <span className="slider-value">
          {numeric !== undefined && Number.isFinite(numeric) ? numeric : "—"}
        </span>
      </div>
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        value={numeric ?? ""}
        placeholder="auto"
        disabled={disabled}
        onChange={(event) => {
          const raw = event.target.value;
          onChange(raw === "" ? "" : Number(raw));
        }}
      />
    </div>
  );
}

interface FieldRendererProps {
  field: ToolField;
  value: unknown;
  onChange: (value: unknown) => void;
  /** Required for `file` fields (renders a compact UploadArea). */
  toolId?: string;
}

/**
 * Renders the right control for each parameter type:
 * select / slider+input / number / switch / textarea / text / compact file row.
 */
export function FieldRenderer({ field, value, onChange, toolId }: FieldRendererProps) {
  const id = useId();
  const datalistId = `${id}-options`;
  const { getRandomSeed, setRandomSeed, formLocked, formRestoring } = useWorkspace();
  const formDisabled = formLocked || formRestoring;
  const isSeed = field.name === "seed" || field.name.endsWith("_seed");
  const randomSeed = !!toolId && isSeed && getRandomSeed(toolId);
  const seedToggle = toolId && isSeed ? (
    <button
      type="button"
      className={`seed-random-btn${randomSeed ? " active" : ""}`}
      title={randomSeed ? "Desativar seed aleatória" : "Ativar seed aleatória"}
      aria-pressed={randomSeed}
      onClick={() => setRandomSeed(toolId, !randomSeed)}
      disabled={formDisabled}
    >
      <IconDice size={12} />
    </button>
  ) : undefined;

  if (field.type === "file") {
    if (!toolId) {
      console.warn(`FieldRenderer: campo file ${field.name} sem toolId`);
      return null;
    }
    return <UploadArea toolId={toolId} field={field} compact label={field.label} />;
  }

  if (field.type === "checkbox") {
    return (
      <label className="switch" data-tip={field.tooltip || undefined}>
        <input
          id={id}
          type="checkbox"
          checked={value === true}
          disabled={formDisabled}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span className="track" />
        <span className="switch-text">
          <span className="switch-title">
            {field.label}
            {field.tooltip && <InfoTip />}
          </span>
          {field.help && <span className="switch-help">{field.help}</span>}
        </span>
      </label>
    );
  }

  if (field.type === "number" || field.type === "integer") {
    const asSlider =
      field.min !== undefined && field.max !== undefined && field.max - field.min <= 620;
    return (
      <div className="field">
        <FieldLabel id={id} field={field} extra={seedToggle} />
        {asSlider ? (
          <SliderField field={field} value={value} onChange={onChange} disabled={randomSeed || formDisabled} />
        ) : (
          <>
            <input
              id={id}
              type="number"
              min={field.min}
              max={field.max}
              step={field.type === "integer" ? 1 : field.step ?? "any"}
              placeholder={randomSeed ? "aleatório" : field.placeholder ?? "padrão"}
              value={value === undefined || value === null ? "" : String(value)}
              disabled={randomSeed || formDisabled}
              onChange={(event) => {
                const raw = event.target.value;
                onChange(raw === "" ? "" : Number(raw));
              }}
              list={field.datalist?.length ? datalistId : undefined}
            />
            {field.datalist?.length ? <Datalist id={datalistId} values={field.datalist} /> : null}
          </>
        )}
        {randomSeed && (
          <p className="hint">Seed aleatória: um novo valor inteiro é sorteado a cada envio.</p>
        )}
        {field.help && <p className="hint">{field.help}</p>}
      </div>
    );
  }

  if (field.type === "select") {
    return (
      <div className="field">
        <FieldLabel id={id} field={field} />
        <select
          id={id}
          value={value === undefined || value === null ? "" : String(value)}
          disabled={formDisabled}
          onChange={(event) => onChange(event.target.value)}
        >
          {field.default === undefined && <option value="">padrão</option>}
          {(field.options || []).map((option) => (
            <option key={option} value={option}>
              {field.optionLabels?.[option] ?? option}
            </option>
          ))}
        </select>
        {field.help && <p className="hint">{field.help}</p>}
      </div>
    );
  }

  if (field.type === "textarea") {
    return <PromptEditor field={field} value={typeof value === "string" ? value : ""} onChange={onChange} />;
  }

  return (
    <div className="field">
      <FieldLabel id={id} field={field} />
      <>
        <input
          id={id}
          type="text"
          placeholder={field.placeholder ?? "padrão"}
          value={typeof value === "string" ? value : ""}
          disabled={formDisabled}
          onChange={(event) => onChange(event.target.value)}
          list={field.datalist?.length ? datalistId : undefined}
        />
        {field.datalist?.length ? <Datalist id={datalistId} values={field.datalist} /> : null}
      </>
      {field.help && <p className="hint">{field.help}</p>}
    </div>
  );
}

/** Chevron used by collapsible sections. */
export function Chevron() {
  return <IconChevronRight size={14} className="chevron" />;
}
