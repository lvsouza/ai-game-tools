import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import type { CharacterCatalog, CharacterPreset } from "../types";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { UploadArea } from "../components/UploadArea";

const EXPORT_NAMES = ["glb", "obj", "ply"];
const PRESET_KEYS = ["seed", "height", "build", "face", "expression", "skin_tone", "eye_color"];
const ADVANCED_KEYS = [
  "expression_strength",
  "materials",
  "variant",
  "gender",
  "ethnicity",
  "rig",
  "helper_joints",
  "identity",
  "expression_vector",
  "pose",
  "translation",
];

function parseExports(value: unknown): string[] {
  if (Array.isArray(value)) {
    const list = value.map(String).filter(Boolean);
    if (list.length) return list;
  }
  if (typeof value === "string" && value.trim()) {
    try {
      const parsed = JSON.parse(value);
      if (Array.isArray(parsed)) {
        const list = parsed.map(String).filter(Boolean);
        if (list.length) return list;
      }
    } catch {
      const list = value.split(",").map((item) => item.trim()).filter(Boolean);
      if (list.length) return list;
    }
  }
  return ["glb"];
}

export function CharacterTool() {
  const tool = useTool("character.create");
  const { getValue, setValue, t, formRestoring } = useWorkspace();
  const [catalog, setCatalog] = useState<CharacterCatalog | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const initialized = useRef(false);
  const toolId = tool?.id || "character.create";

  const fields = useMemo(
    () => Object.fromEntries((tool?.fields || []).map((field) => [field.name, field])),
    [tool]
  );
  const presets = catalog?.presets || [];
  const currentPreset = String(getValue(toolId, "preset") || "neutral");
  const selectedPreset = presets.find((item) => item.id === currentPreset) || null;
  const selectedExports = parseExports(getValue(toolId, "exports"));

  const applyPreset = useCallback(
    (preset: CharacterPreset, toolIdValue: string) => {
      setValue(toolIdValue, "preset", preset.id);
      const recipe = preset.recipe || {};
      for (const key of PRESET_KEYS) {
        if (recipe[key] !== undefined) setValue(toolIdValue, key, recipe[key]);
      }
    },
    [setValue]
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .getCharacterCatalog()
      .then((data) => {
        if (cancelled) return;
        setCatalog(data);
        setError(null);
        if (!initialized.current) {
          initialized.current = true;
          const list = data.presets || [];
          const stored = String(getValue(toolId, "preset") || "");
          const chosen =
            list.find((item) => item.id === stored) ||
            list.find((item) => item.id === "neutral") ||
            list[0];
          if (chosen) applyPreset(chosen, toolId);
          if (!getValue(toolId, "exports")) {
            setValue(toolId, "exports", JSON.stringify(["glb"]));
          }
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applyPreset, getValue, setValue, toolId]);

  if (!tool) return null;

  const toggleExport = (name: string, checked: boolean) => {
    const current = new Set(selectedExports);
    if (checked) current.add(name);
    else if (name !== "glb") current.delete(name);
    if (current.size === 0) current.add("glb");
    setValue(toolId, "exports", JSON.stringify([...current]));
  };

  return (
    <>
      {loading && <p className="hint">{t("Loading character catalog…")}</p>}
      {error && <p className="hint error-text">{error}</p>}
      <p className="hint">
        {t("Experimental GNM: rigged characters with basic PBR materials. No skin textures, hair or clothing yet.")}
      </p>

      <FormSection
        title={t("Character preset")}
        description={t("Ready characters: pick one and adjust a few controls.")}
      >
        <div className="vegetation-results" role="listbox" aria-label={t("Character presets")}>
          {presets.map((preset) => (
            <button
              key={preset.id}
              type="button"
              role="option"
              aria-selected={preset.id === currentPreset}
              className={`btn subtle small${preset.id === currentPreset ? " selected" : ""}`}
              disabled={formRestoring}
              onClick={() => applyPreset(preset, toolId)}
              title={preset.description || preset.label}
            >
              {t(preset.label)}
            </button>
          ))}
        </div>
        {selectedPreset?.description && (
          <p className="hint">{t(selectedPreset.description)}</p>
        )}
      </FormSection>

      <FormSection title={t("Main settings")}>
        {fields.seed && (
          <FieldRenderer
            field={fields.seed}
            toolId={toolId}
            value={getValue(toolId, "seed")}
            onChange={(next) => setValue(toolId, "seed", next)}
          />
        )}
        {fields.height && (
          <FieldRenderer
            field={fields.height}
            toolId={toolId}
            value={getValue(toolId, "height")}
            onChange={(next) => setValue(toolId, "height", next)}
          />
        )}
        {fields.build && (
          <FieldRenderer
            field={fields.build}
            toolId={toolId}
            value={getValue(toolId, "build")}
            onChange={(next) => setValue(toolId, "build", next)}
          />
        )}
        {fields.face && (
          <FieldRenderer
            field={fields.face}
            toolId={toolId}
            value={getValue(toolId, "face")}
            onChange={(next) => setValue(toolId, "face", next)}
          />
        )}
        {fields.expression && (
          <FieldRenderer
            field={fields.expression}
            toolId={toolId}
            value={getValue(toolId, "expression")}
            onChange={(next) => setValue(toolId, "expression", next)}
          />
        )}
        {fields.skin_tone && (
          <FieldRenderer
            field={fields.skin_tone}
            toolId={toolId}
            value={getValue(toolId, "skin_tone")}
            onChange={(next) => setValue(toolId, "skin_tone", next)}
          />
        )}
        {fields.eye_color && (
          <FieldRenderer
            field={fields.eye_color}
            toolId={toolId}
            value={getValue(toolId, "eye_color")}
            onChange={(next) => setValue(toolId, "eye_color", next)}
          />
        )}
      </FormSection>

      <FormSection title={t("Exports")}>
        <div className="vegetation-exports">
          {EXPORT_NAMES.map((name) => (
            <label key={name} className="checkbox-row">
              <input
                type="checkbox"
                checked={selectedExports.includes(name)}
                disabled={formRestoring}
                onChange={(event) => toggleExport(name, event.target.checked)}
              />
              <span>{name.toUpperCase()}</span>
            </label>
          ))}
        </div>
        <p className="hint">
          {t("GLB is rigged with skeleton, skin weights and PBR materials. recipe.json and summary.json are always saved.")}
        </p>
      </FormSection>

      <details className="vegetation-advanced">
        <summary>{t("Advanced")}</summary>
        {ADVANCED_KEYS.map((key) =>
          fields[key] ? (
            <FieldRenderer
              key={key}
              field={fields[key]}
              toolId={toolId}
              value={getValue(toolId, key)}
              onChange={(next) => setValue(toolId, key, next)}
            />
          ) : null
        )}
        {fields.recipe_file && (
          <UploadArea
            toolId={toolId}
            field={fields.recipe_file}
            label={t("Recipe file (.json)")}
          />
        )}
        <p className="hint">
          {t("Full identity, expression and pose controls are available through the Python SDK: aigametools.character.create(...).")}
        </p>
      </details>
    </>
  );
}
