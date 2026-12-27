import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useWorkspace, useTool } from "../state/store";
import type {
  ToolField,
  VegetationCatalogItem,
  VegetationSchema,
} from "../types";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { UploadArea } from "../components/UploadArea";
import { FormField } from "../components/FormControls";

const PRIMARY_KEYS = new Set(["species", "seed", "height", "variant"]);
const SKIP_RECIPE_KEYS = new Set([
  ...PRIMARY_KEYS,
  "kind",
  "version",
  "name",
  "lod",
  "asset",
  "paint",
  "branchSketch",
  "shader",
  "images",
  "growth",
  "rootSite",
  "epiphytes",
  "deadStubs",
  "phenology",
  "leafSource",
  "barkSource",
  "prairieMesh",
  "sterile",
  "arching",
]);

const KIND_LABELS: Record<string, string> = {
  tree: "Trees",
  shrub: "Shrubs",
  grass: "Grasses",
  flower: "Flowers",
  crop: "Crops",
  fern: "Ferns",
  cactus: "Cacti",
  succulent: "Succulents",
  bamboo: "Bamboo",
  tropical: "Tropical plants",
  fungus: "Fungi",
  debris: "Forest debris",
  moss: "Mosses",
  aquatic: "Aquatic plants",
  climber: "Climbers",
  scrub: "Scrub",
  herb: "Herbs",
  plantation: "Plantation crops",
  ornamental: "Ornamentals",
  landscaping: "Landscaping",
  carnivorous: "Carnivorous plants",
  marine: "Marine flora",
  berry: "Berry plants",
  epiphyte: "Epiphytes",
  marsh: "Marsh plants",
  liverwort: "Liverworts",
  lichen: "Lichens",
  shore: "Shoreline",
  reef: "Reef scenery",
  rock: "Rocks",
};

const FIELD_LABELS: Record<string, string> = {
  width: "Width",
  depth: "Depth",
  radius: "Radius",
  spread: "Spread",
  density: "Density",
  leaf: "Leaf colour",
  tips: "Tip colour",
  bark: "Bark colour",
  underside: "Underside colour",
  autumnColour: "Autumn colour",
  autumn: "Autumn amount",
  leafRoughness: "Leaf roughness",
  roundness: "Roundness",
  fractures: "Fractures",
  layers: "Layers",
  pores: "Pores",
  roughness: "Roughness",
  lichen: "Lichen",
  grain: "Grain",
  relief: "Relief",
  matrix: "Matrix colour",
  mineral: "Mineral colour",
  pattern: "Pattern",
  detail: "Detail",
  resolution: "Texture resolution",
  barkResolution: "Bark resolution",
  habit: "Habit",
  shape: "Shape",
  barkType: "Bark type",
  foliage: "Foliage",
  variation: "Variation",
  count: "Count",
  branchCards: "Branch cards",
  cardLeaves: "Card leaves",
  leafWidth: "Leaf width",
  leafBend: "Leaf bend",
  leafRibs: "Leaf ribs",
  leafTeeth: "Leaf teeth",
  leafLobes: "Leaf lobes",
  lobeDepth: "Lobe depth",
  leafPairs: "Leaf pairs",
  pinnae: "Pinnae",
  leafFingers: "Leaf fingers",
  needleBundle: "Needle bundle",
  needleRise: "Needle rise",
  scaleRows: "Scale rows",
  toothDepth: "Tooth depth",
  asymmetry: "Asymmetry",
  apex: "Apex",
  basalNotch: "Basal notch",
  splitTip: "Split tip",
  taper: "Taper",
  venation: "Venation",
  veinWidth: "Vein width",
  arrangement: "Arrangement",
  whorlSize: "Whorl size",
  leafSpacing: "Leaf spacing",
  terminalLeaf: "Terminal leaf",
  leafCurl: "Leaf curl",
  leafTwist: "Leaf twist",
  leafFold: "Leaf fold",
  leafCup: "Leaf cup",
  leafAge: "Leaf age",
  organ: "Organ",
  organDensity: "Organ density",
  organSize: "Organ size",
  organColour: "Organ colour",
  grooveScale: "Groove scale",
  grooveDepth: "Groove depth",
  grainLean: "Grain lean",
  peelLift: "Peel lift",
  peelAmount: "Peel amount",
  barkTransition: "Bark transition",
  twigSmooth: "Twig smoothness",
  youngBark: "Young bark colour",
  branchCardsDetail: "Branch cards detail",
};

const EXPORT_LABELS: Record<string, string> = {
  glb: "GLB",
  gltf: "glTF",
  obj: "OBJ",
  obj_mesh: "OBJ mesh",
  fbx: "FBX",
  ply: "PLY",
  stl: "STL",
  usdz: "USDZ",
  ptt: "PTT",
  lods: "LODs",
  maps: "PBR maps",
  atlas: "Impostor atlas",
  sprites: "Sprites",
  snapshot: "PNG snapshot",
  engine: "Engine/Nanite",
  rig: "Rig + wind",
  growth: "Growth report",
  leaves: "Leaf transforms",
  shader_graph: "Shader graph",
  collision: "Collision",
  shader_wind: "Shader wind",
};

const COMMON_EXPORTS = [
  "glb",
  "lods",
  "maps",
  "atlas",
  "sprites",
  "snapshot",
  "engine",
];

function parseRecipe(value: unknown): Record<string, unknown> {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return { ...(value as Record<string, unknown>) };
  }
  if (typeof value !== "string" || !value.trim()) return {};
  try {
    const parsed = JSON.parse(value);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : {};
  } catch {
    return {};
  }
}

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
      const list = value
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean);
      if (list.length) return list;
    }
  }
  return ["glb"];
}

function fieldLabel(key: string, t: (key: string) => string): string {
  return t(FIELD_LABELS[key] || key.replace(/([a-z])([A-Z])/g, "$1 $2"));
}

function isSimpleValue(value: unknown, schema: VegetationSchema, key: string): boolean {
  if (value === null || value === undefined) return false;
  if (typeof value === "boolean" || typeof value === "number") return true;
  if (typeof value === "string") {
    if (/^#[0-9a-f]{6}$/i.test(value)) return true;
    const choices = schema.options?.[key];
    if (Array.isArray(choices) && choices.length <= 24) return true;
    if (["detail", "resolution", "barkResolution"].includes(key)) return true;
  }
  return false;
}

export function VegetationTool() {
  const tool = useTool("vegetation.create");
  const { getValue, setValue, t, locale, formRestoring } = useWorkspace();
  const [catalog, setCatalog] = useState<VegetationCatalogItem[]>([]);
  const [schema, setSchema] = useState<VegetationSchema | null>(null);
  const [speciesSchema, setSpeciesSchema] = useState<VegetationSchema | null>(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const initialized = useRef(false);
  const schemaSpeciesRef = useRef("");

  const toolId = tool?.id || "vegetation.create";
  const fields = useMemo(
    () => Object.fromEntries((tool?.fields || []).map((field) => [field.name, field])),
    [tool]
  );

  const currentKind = String(getValue(toolId, "kind") || "");
  const currentSpecies = String(getValue(toolId, "species") || "");
  const rawRecipe = getValue(toolId, "recipe");
  const extras = useMemo(() => parseRecipe(rawRecipe), [rawRecipe]);
  const selectedItem = useMemo(
    () => catalog.find((item) => item.name === currentSpecies) || null,
    [catalog, currentSpecies]
  );
  const selectedKind = currentKind || selectedItem?.kind || "tree";

  const loadSpecies = useCallback(
    async (item: VegetationCatalogItem, applyPreset: boolean, toolIdValue: string) => {
      try {
        const nextSchema = await api.getVegetationSchema(item.name);
        schemaSpeciesRef.current = item.name;
        setSpeciesSchema(nextSchema);
        setValue(toolIdValue, "kind", item.kind || "tree");
        setValue(toolIdValue, "species", item.name);
        if (applyPreset) {
          const preset = nextSchema.preset || {};
          const variants = nextSchema.variantChoices?.length
            ? nextSchema.variantChoices
            : item.variants || [];
          const nextExtras: Record<string, unknown> = {};
          for (const [key, value] of Object.entries(preset)) {
            if (!PRIMARY_KEYS.has(key)) nextExtras[key] = value;
          }
          setValue(toolIdValue, "recipe", JSON.stringify(nextExtras));
          setValue(toolIdValue, "seed", preset.seed ?? 42);
          setValue(toolIdValue, "height", preset.height ?? 1);
          setValue(
            toolIdValue,
            "variant",
            preset.variant && variants.includes(String(preset.variant))
              ? preset.variant
              : variants[0] || ""
          );
          setValue(toolIdValue, "exports", JSON.stringify(["glb"]));
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    },
    [setValue]
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([api.getVegetationCatalog(), api.getVegetationSchema()])
      .then(([catalogData, schemaData]) => {
        if (cancelled) return;
        const items = catalogData.items || [];
        setCatalog(items);
        setSchema(schemaData);
        setError(null);
        if (!initialized.current) {
          initialized.current = true;
          const species = String(getValue(toolId, "species") || "");
          const hasRecipe = Boolean(getValue(toolId, "recipe") || getValue(toolId, "recipe_file"));
          if (species) {
            void loadSpecies(
              items.find((item) => item.name === species) || { name: species, kind: String(getValue(toolId, "kind") || "tree") },
              !hasRecipe,
              toolId
            );
          } else if (!hasRecipe && items.length) {
            const preferred =
              items.find((item) => item.name === "English Oak") ||
              items.find((item) => item.kind === "tree") ||
              items[0];
            if (preferred) void loadSpecies(preferred, true, toolId);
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
  }, [getValue, loadSpecies, toolId]);

  useEffect(() => {
    if (!currentSpecies || schemaSpeciesRef.current === currentSpecies) return;
    schemaSpeciesRef.current = currentSpecies;
    api
      .getVegetationSchema(currentSpecies)
      .then((nextSchema) => setSpeciesSchema(nextSchema))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, [currentSpecies]);

  const kinds = useMemo(() => {
    const set = new Set<string>();
    if (Array.isArray(schema?.kinds)) {
      for (const kind of schema.kinds) {
        if (typeof kind === "string" && kind) set.add(kind);
      }
    }
    for (const item of catalog) {
      if (item.kind) set.add(item.kind);
    }
    const label = (kind: string) => t(KIND_LABELS[kind] || kind);
    return [...set].sort((a, b) => label(a).localeCompare(label(b), locale));
  }, [catalog, schema, t, locale]);

  const filtered = useMemo(() => {
    const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return catalog
      .filter((item) => {
        if (selectedKind && selectedKind !== "all" && item.kind !== selectedKind) return false;
        if (!terms.length) return true;
        const haystack = [
          item.name,
          item.botanicalName,
          item.type,
          item.alias,
          ...(item.tags || []),
          ...(item.habitats || []),
          ...(item.traits || []),
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        return terms.every((term) => haystack.includes(term));
      })
      .slice(0, 40);
  }, [catalog, query, selectedKind]);

  const activeSchema = speciesSchema || schema;
  const mergedLimits = useMemo(() => {
    const base = activeSchema?.limits || {};
    return {
      ...base,
      ...(activeSchema?.limitsByKind?.plant || {}),
      ...(activeSchema?.limitsByKind?.nature || {}),
      ...(activeSchema?.limitsByKind?.rock || {}),
      ...(activeSchema?.limitsBySpecies || {}),
    } as Record<string, [number, number]>;
  }, [activeSchema]);

  const displayRecipe = useMemo(() => {
    const preset = speciesSchema?.preset || {};
    return { ...preset, ...extras } as Record<string, unknown>;
  }, [extras, speciesSchema]);

  const exportChoices = useMemo(() => {
    const allowed = activeSchema?.capabilities?.[selectedKind];
    const result = [...COMMON_EXPORTS];
    for (const key of ["rig", "growth", "leaves", "shader_graph", "fbx", "gltf", "obj"]) {
      if (!Array.isArray(allowed) || allowed.includes(key)) result.push(key);
    }
    return result;
  }, [activeSchema, selectedKind]);

  const selectedExports = parseExports(getValue(toolId, "exports"));
  const variants = useMemo(() => {
    const fromSchema = speciesSchema?.variantChoices;
    if (fromSchema?.length) return fromSchema;
    if (selectedItem?.variants?.length) return selectedItem.variants;
    const kindVariants = schema?.assetVariants?.[selectedKind];
    return Array.isArray(kindVariants) ? kindVariants : [];
  }, [schema, selectedItem, selectedKind, speciesSchema]);

  const updateExtra = (key: string, value: unknown) => {
    const next = { ...extras };
    if (value === "" || value === undefined || value === null) delete next[key];
    else next[key] = value;
    setValue(toolId, "recipe", JSON.stringify(next));
  };

  const selectKind = (kind: string) => {
    setValue(toolId, "kind", kind);
    if (kind === "all") return;
    const candidates = catalog.filter((item) => item.kind === kind);
    const current = candidates.find((item) => item.name === currentSpecies);
    const next = current || candidates[0];
    if (next) void loadSpecies(next, true, toolId);
  };

  const toggleExport = (name: string, checked: boolean) => {
    const current = new Set(selectedExports);
    if (checked) current.add(name);
    else if (name !== "glb") current.delete(name);
    if (current.size === 0) current.add("glb");
    setValue(toolId, "exports", JSON.stringify([...current]));
  };

  if (!tool) return null;

  const simpleEntries = Object.entries(displayRecipe)
    .filter(([key, value]) => !SKIP_RECIPE_KEYS.has(key) && isSimpleValue(value, activeSchema || {}, key))
    .slice(0, 36);

  const renderSimpleField = (key: string, value: unknown) => {
    const limits = mergedLimits[key];
    const choicesRaw = activeSchema?.options?.[key];
    const choices = Array.isArray(choicesRaw) ? choicesRaw.map(String) : [];
    let type: ToolField["type"] = "text";
    if (typeof value === "boolean") type = "checkbox";
    else if (typeof value === "number") {
      type = (activeSchema as Record<string, unknown> | null)?.integers &&
        Array.isArray((activeSchema as Record<string, unknown>).integers) &&
        ((activeSchema as Record<string, unknown>).integers as unknown[]).includes(key)
        ? "integer"
        : "number";
    } else if (typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value)) {
      type = "text";
    } else if (choices.length) {
      type = "select";
    }
    if (!choices.length && key === "detail") {
      choices.push("balanced", "closeup");
    }
    if (!choices.length && key === "resolution") {
      choices.push("256", "512", "1024", "2048", "4096");
    }
    if (!choices.length && key === "barkResolution") {
      choices.push("256", "512", "1024", "2048");
    }
    if (type === "select" && !choices.length) type = "text";
    const field: ToolField = {
      name: key,
      label: fieldLabel(key, t),
      type,
      min: limits?.[0],
      max: limits?.[1],
      step: typeof value === "number" && Number.isInteger(value) ? 1 : 0.01,
      options: type === "select" ? choices : undefined,
      default: typeof value === "number" ? value : undefined,
    };
    return (
      <FieldRenderer
        key={key}
        field={field}
        value={value}
        onChange={(next) => updateExtra(key, next)}
      />
    );
  };

  return (
    <>
      {loading && <p className="hint">{t("Loading catalog…")}</p>}
      {error && <p className="hint error-text">{error}</p>}

      <FormSection title={t("Object")}>
        <FormField label={t("Type")} htmlFor={false}>
          <select
            value={selectedKind || "tree"}
            disabled={formRestoring}
            onChange={(event) => selectKind(event.target.value)}
            aria-label={t("Type")}
          >
            {kinds.map((kind) => (
              <option key={kind} value={kind}>
                {t(KIND_LABELS[kind] || kind)}
              </option>
            ))}
          </select>
        </FormField>

        <FormField label={t("Search species or model")} htmlFor={false}>
          <input
            type="search"
            value={query}
            disabled={formRestoring}
            placeholder={t("e.g. oak, boulder, blue fescue…")}
            onChange={(event) => setQuery(event.target.value)}
          />
        </FormField>

        <div className="vegetation-results" role="listbox" aria-label={t("Results")}>
          {filtered.length === 0 && <p className="hint">{t("No matching models.")}</p>}
          {filtered.map((item) => (
            <button
              key={item.name}
              type="button"
              role="option"
              aria-selected={item.name === currentSpecies}
              className={`btn subtle small${item.name === currentSpecies ? " selected" : ""}`}
              disabled={formRestoring}
              onClick={() => void loadSpecies(item, true, toolId)}
              title={item.botanicalName || item.type || item.kind}
            >
              {item.name}
            </button>
          ))}
        </div>
        {selectedItem && (
          <p className="hint">
            {selectedItem.name}
            {selectedItem.botanicalName ? ` · ${selectedItem.botanicalName}` : ""}
            {selectedItem.kind ? ` · ${t(KIND_LABELS[selectedItem.kind] || selectedItem.kind)}` : ""}
          </p>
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
            field={{
              ...fields.height,
              min: mergedLimits.height?.[0],
              max: mergedLimits.height?.[1],
            }}
            value={getValue(toolId, "height")}
            onChange={(next) => setValue(toolId, "height", next)}
          />
        )}
        {fields.variant && (
          <FieldRenderer
            field={{
              ...fields.variant,
              type: variants.length ? "select" : "text",
              options: variants.length ? variants : undefined,
            }}
            value={getValue(toolId, "variant")}
            onChange={(next) => setValue(toolId, "variant", next)}
          />
        )}
      </FormSection>

      {simpleEntries.length > 0 && (
        <FormSection title={t("Object settings")}>
          {simpleEntries.map(([key, value]) => renderSimpleField(key, value))}
        </FormSection>
      )}

      <FormSection title={t("Exports")}>
        <div className="vegetation-exports">
          {exportChoices.map((name) => (
            <label key={name} className="checkbox-row">
              <input
                type="checkbox"
                checked={selectedExports.includes(name)}
                disabled={formRestoring}
                onChange={(event) => toggleExport(name, event.target.checked)}
              />
              <span>{t(EXPORT_LABELS[name] || name)}</span>
            </label>
          ))}
        </div>
        <p className="hint">
          {t("Exports are generated in one job and saved to history/assets.")}
        </p>
      </FormSection>

      <details className="vegetation-advanced">
        <summary>{t("Advanced recipe file")}</summary>
        {fields.recipe_file && (
          <UploadArea
            toolId={toolId}
            field={fields.recipe_file}
            label={t("Recipe file (.json)")}
          />
        )}
        <p className="hint">
          {t(
            "Use branch sketches, bark/leaf painting and shader graphs from Python helpers or upload a full TreeGen JSON recipe."
          )}
        </p>
      </details>
    </>
  );
}
