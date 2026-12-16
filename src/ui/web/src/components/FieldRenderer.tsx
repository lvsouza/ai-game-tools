import { useEffect, useId, useRef } from "react";
import type { ToolField } from "../types";
import { useWorkspace } from "../state/store";
import { IconChevronRight, IconDice } from "./icons";
import { UploadArea } from "./UploadArea";
import {
  FormField,
  SliderControl,
  SwitchControl,
} from "./FormControls";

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
  const { formRestoring } = useWorkspace();
  const disabled = formRestoring;
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const text = typeof value === "string" ? value : "";
  const showCounter = counter ?? ["prompt", "text", "lyrics", "negative"].includes(field?.name || "");
  const isRequired = required ?? field?.required;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 68), 220)}px`;
  }, [text]);

  return (
    <FormField
      id={id}
      label={label || field?.label}
      required={isRequired}
      hint={field?.help}
      tooltip={field?.tooltip}
      className="prompt-field"
    >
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
    </FormField>
  );
}

interface FieldRendererProps {
  field: ToolField;
  value: unknown;
  onChange: (value: unknown) => void;
  toolId?: string;
}

export function FieldRenderer({ field, value, onChange, toolId }: FieldRendererProps) {
  const id = useId();
  const datalistId = `${id}-options`;
  const { getRandomSeed, setRandomSeed, formRestoring } = useWorkspace();
  const formDisabled = formRestoring;
  const isSeed = field.name === "seed" || field.name.endsWith("_seed");
  const randomSeed = !!toolId && isSeed && getRandomSeed(toolId);
  const seedToggle = toolId && isSeed ? (
    <button
      type="button"
      className={`seed-random-btn${randomSeed ? " active" : ""}`}
      title={randomSeed ? "Desativar seed aleatória" : "Ativar seed aleatória"}
      aria-label={randomSeed ? "Desativar seed aleatória" : "Ativar seed aleatória"}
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
      <div className="field switch-field">
        <SwitchControl
          id={id}
          label={field.label}
          description={field.help}
          tooltip={field.tooltip}
          checked={value === true}
          disabled={formDisabled}
          onChange={onChange}
        />
      </div>
    );
  }

  if (field.type === "number" || field.type === "integer") {
    const asSlider =
      field.min !== undefined && field.max !== undefined && field.max - field.min <= 620;
    const hint = randomSeed
      ? "Seed aleatória: um novo valor inteiro é sorteado a cada envio."
      : field.help;
    return (
      <FormField
        id={id}
        label={field.label}
        required={field.required}
        tooltip={field.tooltip}
        hint={hint}
        action={seedToggle}
      >
        {asSlider ? (
          <SliderControl
            id={id}
            min={field.min ?? 0}
            max={field.max ?? 100}
            step={field.step ?? 1}
            value={value}
            disabled={randomSeed || formDisabled}
            placeholder={randomSeed ? "aleatório" : "padrão"}
            onChange={onChange}
          />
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
      </FormField>
    );
  }

  if (field.type === "select") {
    return (
      <FormField
        id={id}
        label={field.label}
        required={field.required}
        tooltip={field.tooltip}
        hint={field.help}
      >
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
      </FormField>
    );
  }

  if (field.type === "textarea") {
    return <PromptEditor field={field} value={typeof value === "string" ? value : ""} onChange={onChange} />;
  }

  return (
    <FormField
      id={id}
      label={field.label}
      required={field.required}
      tooltip={field.tooltip}
      hint={field.help}
    >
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
    </FormField>
  );
}

export function Chevron() {
  return <IconChevronRight size={14} className="chevron" />;
}
