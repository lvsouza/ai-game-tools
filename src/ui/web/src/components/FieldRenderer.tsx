import { useId } from "react";
import type { ToolField } from "../types";
import { useWorkspace } from "../state/store";
import { ChevronRight, Dices } from "lucide-react";
import { UploadArea } from "./UploadArea";
import { MultiUploadArea } from "./MultiUploadArea";
import {
  FormField,
  SliderControl,
  SwitchControl,
} from "./FormControls";
import { PromptTextarea } from "./PromptTextarea";

function Datalist({ id, values }: { id: string; values: string[] }) {
  return (
    <datalist id={id}>
      {values.map((value) => (
        <option key={value} value={value} />
      ))}
    </datalist>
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
  const { getRandomSeed, setRandomSeed, formRestoring, t } = useWorkspace();
  const formDisabled = formRestoring;
  const isSeed = field.name === "seed" || field.name.endsWith("_seed");
  const randomSeed = !!toolId && isSeed && getRandomSeed(toolId);
  const seedToggle = toolId && isSeed ? (
    <button
      type="button"
      className={`seed-random-btn${randomSeed ? " active" : ""}`}
      title={randomSeed ? t("Disable random seed") : t("Enable random seed")}
      aria-label={randomSeed ? t("Disable random seed") : t("Enable random seed")}
      aria-pressed={randomSeed}
      onClick={() => setRandomSeed(toolId, !randomSeed)}
      disabled={formDisabled}
    >
      <Dices size={12} />
    </button>
  ) : undefined;

  if (field.type === "file") {
    if (!toolId) {
      console.warn(`FieldRenderer: file field ${field.name} without toolId`);
      return null;
    }
    if (field.multiple) {
      return <MultiUploadArea toolId={toolId} field={field} startIndex={1} />;
    }
    return (
      <UploadArea
        toolId={toolId}
        field={field}
        compact
        label={field.label}
        preview={Boolean(field.mask_source_field)}
      />
    );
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
      ? t("Random seed: a new integer value is drawn on every submit.")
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
            placeholder={randomSeed ? t("random") : t("default")}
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
              placeholder={randomSeed ? t("random") : field.placeholder ?? t("default")}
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
          {field.default === undefined && <option value="">{t("default")}</option>}
          {(field.options || []).map((option) => (
            <option key={option} value={option}>
              {t(field.optionLabels?.[option] ?? option)}
            </option>
          ))}
        </select>
      </FormField>
    );
  }

  if (field.type === "textarea") {
    return (
      <PromptTextarea
        toolId={toolId || ""}
        field={field}
        value={typeof value === "string" ? value : ""}
        onChange={(next) => onChange(next)}
      />
    );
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
        placeholder={field.placeholder ?? t("default")}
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
  return <ChevronRight size={14} className="chevron" />;
}
