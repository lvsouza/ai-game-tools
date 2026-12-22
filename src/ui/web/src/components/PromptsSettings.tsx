import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import type { PromptDefaults, PromptOverrides } from "../types";
import { Check, Languages, LoaderCircle, RotateCcw, Save, Sparkles, WandSparkles } from "lucide-react";

const EMPTY_OVERRIDES: PromptOverrides = {
  naming: { job: "", asset: "" },
  translate: "",
  improve: {},
};

const IMPROVE_PREFIX = "improve:";

function overrideFor(overrides: PromptOverrides, key: string): string {
  if (key === "naming.job") return overrides.naming.job;
  if (key === "naming.asset") return overrides.naming.asset;
  if (key === "translate") return overrides.translate;
  if (key.startsWith(IMPROVE_PREFIX)) {
    return overrides.improve[key.slice(IMPROVE_PREFIX.length)] || "";
  }
  return "";
}

function defaultFor(defaults: PromptDefaults | null, key: string): string {
  if (!defaults) return "";
  if (key === "naming.job") return defaults.naming.job;
  if (key === "naming.asset") return defaults.naming.asset;
  if (key === "translate") return defaults.translate;
  if (key.startsWith(IMPROVE_PREFIX)) {
    return (
      defaults.improve[key.slice(IMPROVE_PREFIX.length)] || defaults.improve.default || ""
    );
  }
  return "";
}

function patchFor(key: string, value: string) {
  if (key === "naming.job") return { naming: { job: value } };
  if (key === "naming.asset") return { naming: { asset: value } };
  if (key === "translate") return { translate: value };
  return { improve: { [key.slice(IMPROVE_PREFIX.length)]: value } };
}

interface PromptEditorProps {
  id: string;
  label: string;
  hint?: string;
  value: string;
  variables?: string[];
  overridden: boolean;
  dirty: boolean;
  saving: boolean;
  onChange: (value: string) => void;
  onSave: () => void;
  onReset: () => void;
}

function PromptEditor({
  id,
  label,
  hint,
  value,
  variables,
  overridden,
  dirty,
  saving,
  onChange,
  onSave,
  onReset,
}: PromptEditorProps) {
  const { t } = useWorkspace();
  return (
    <div className="prompt-editor">
      <label className="prompt-editor-label" htmlFor={id}>
        {label}
      </label>
      {hint && <p className="muted prompt-editor-hint">{hint}</p>}
      <textarea
        id={id}
        className="prompt-editor-textarea"
        value={value}
        spellCheck={false}
        onChange={(event) => onChange(event.target.value)}
      />
      {variables && variables.length > 0 && (
        <div className="prompt-editor-variables">
          <span className="muted">{t("Available placeholders")}:</span>
          {variables.map((name) => (
            <code key={name}>{`{${name}}`}</code>
          ))}
        </div>
      )}
      <div className="prompt-editor-actions">
        {overridden && (
          <span className="prompt-editor-badge">
            <Check size={12} /> {t("Customized")}
          </span>
        )}
        <button
          type="button"
          className="btn ghost small"
          disabled={!overridden || saving}
          onClick={onReset}
        >
          <RotateCcw size={13} /> {t("Restore default")}
        </button>
        <button
          type="button"
          className="btn primary small"
          disabled={!dirty || saving}
          onClick={onSave}
        >
          {saving ? <LoaderCircle size={13} className="spinner" /> : <Save size={13} />}{" "}
          {t("Save")}
        </button>
      </div>
    </div>
  );
}

export function PromptsSettings() {
  const { config, t, toast } = useWorkspace();
  const [defaults, setDefaults] = useState<PromptDefaults | null>(null);
  const [overrides, setOverrides] = useState<PromptOverrides>(EMPTY_OVERRIDES);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [improveKey, setImproveKey] = useState("default");

  useEffect(() => {
    let alive = true;
    setLoading(true);
    Promise.all([api.getUiState(), api.getPromptDefaults()])
      .then(([state, promptDefaults]) => {
        if (!alive) return;
        setOverrides(state.prompts || EMPTY_OVERRIDES);
        setDefaults(promptDefaults);
      })
      .catch((error) => {
        if (!alive) return;
        toast(error instanceof Error ? error.message : String(error), "error");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [toast]);

  const improveOptions = useMemo(() => {
    const keys = new Set<string>([
      ...Object.keys(defaults?.improve || {}),
      ...Object.keys(overrides.improve || {}),
    ]);
    keys.delete("default");
    const label = (key: string) => {
      const [toolId, field] = key.split(":", 2);
      const tool = config?.tools?.[toolId];
      const fieldLabel =
        tool?.fields?.find((item) => item.name === field)?.label || field;
      return `${tool?.label || toolId} · ${fieldLabel}`;
    };
    return Array.from(keys).sort((a, b) => label(a).localeCompare(label(b)));
  }, [config, defaults, overrides]);

  const valueFor = (key: string): string =>
    drafts[key] !== undefined
      ? drafts[key]
      : overrideFor(overrides, key) || defaultFor(defaults, key);

  const dirtyFor = (key: string): boolean =>
    valueFor(key) !== (overrideFor(overrides, key) || defaultFor(defaults, key));

  const save = async (key: string, text: string): Promise<void> => {
    if (saving) return;
    const normalized = text.trim() === defaultFor(defaults, key).trim() ? "" : text;
    setSaving(key);
    try {
      const state = await api.updateUiState({ prompts: patchFor(key, normalized) });
      setOverrides(state.prompts || EMPTY_OVERRIDES);
      setDrafts((current) => {
        const next = { ...current };
        delete next[key];
        return next;
      });
      toast(t("Saved."), "ok");
    } catch (error) {
      toast(
        t("Failed to save prompts: {error}", {
          error: error instanceof Error ? error.message : String(error),
        }),
        "error"
      );
    } finally {
      setSaving(null);
    }
  };

  const editor = (
    key: string,
    label: string,
    hint?: string,
    variables?: string[]
  ) => (
    <PromptEditor
      id={`prompt-editor-${key.replace(/[^a-z0-9]+/gi, "-")}`}
      label={label}
      hint={hint}
      value={valueFor(key)}
      variables={variables}
      overridden={Boolean(overrideFor(overrides, key))}
      dirty={dirtyFor(key)}
      saving={saving === key}
      onChange={(value) =>
        setDrafts((current) => ({ ...current, [key]: value }))
      }
      onSave={() => void save(key, valueFor(key))}
      onReset={() => {
        setDrafts((current) => {
          const next = { ...current };
          delete next[key];
          return next;
        });
        void save(key, "");
      }}
    />
  );

  if (loading && !defaults) {
    return (
      <div className="settings-loading">
        <span className="spinner" /> {t("Loading prompts…")}
      </div>
    );
  }

  const namingVariables = defaults?.naming.variables;

  return (
    <section className="settings-section" aria-label={t("AI prompts")}>
      <div className="settings-tools-head">
        <div>
          <h3>{t("AI prompts")}</h3>
          <p className="muted">
            {t(
              "Customize the instructions used by the local model for naming, translation and inline prompt improvement. Fields left at the default use the built-in prompts."
            )}
          </p>
        </div>
      </div>

      <div className="settings-card">
        <h3>
          <WandSparkles size={15} /> {t("Job and asset naming")}
        </h3>
        <p className="muted">
          {t(
            "Used to name the job and each generated file. The asset prompt receives the base name of the first asset so sibling outputs (LODs, maps, formats) stay consistent."
          )}
        </p>
        {editor(
          "naming.job",
          t("Job name prompt"),
          undefined,
          namingVariables?.job
        )}
        {editor(
          "naming.asset",
          t("Asset name prompt"),
          undefined,
          namingVariables?.asset
        )}
      </div>

      <div className="settings-card">
        <h3>
          <Languages size={15} /> {t("Translation")}
        </h3>
        <p className="muted">
          {t(
            "System prompt used by the translate button and by the first step of prompt improvement."
          )}
        </p>
        {editor("translate", t("Translation prompt"))}
      </div>

      <div className="settings-card">
        <h3>
          <Sparkles size={15} /> {t("Prompt improvement")}
        </h3>
        <p className="muted">
          {t(
            "Guide used by the improve button after translation. Music prompts and lyrics may use ACE-Step's native formatter instead of the local model."
          )}
        </p>
        <label className="prompt-editor-picker">
          <span>{t("Guide")}</span>
          <select value={improveKey} onChange={(event) => setImproveKey(event.target.value)}>
            <option value="default">{t("Default guide")}</option>
            {improveOptions.map((key) => {
              const [toolId, field] = key.split(":", 2);
              const tool = config?.tools?.[toolId];
              const fieldLabel =
                tool?.fields?.find((item) => item.name === field)?.label || field;
              return (
                <option key={key} value={key}>
                  {tool?.label || toolId} · {fieldLabel}
                </option>
              );
            })}
          </select>
        </label>
        {editor(`${IMPROVE_PREFIX}${improveKey}`, t("Improvement guide"))}
      </div>
    </section>
  );
}
