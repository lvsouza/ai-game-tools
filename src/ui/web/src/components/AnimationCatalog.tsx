import { useEffect, useMemo, useState } from "react";
import {
  durationLabel,
  filterClips,
  groupClipsByRig,
  loadCatalog,
  prettyName,
  type Catalog,
  type CatalogClip,
} from "../animation/catalog";
import { animationEngine } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { useWorkspace } from "../state/store";
import { compatibleRigs, KIND_LABEL, RIG_KIND } from "../animation/kinds";
import { Collapsible } from "./AdvancedSettings";
import { Search } from "lucide-react";

const TOOL_ID = "animation.create";

/** Searchable catalog of ready-made animations (Mesh2Motion, CC0). */
export function AnimationCatalog() {
  const { setFile, toast, t } = useWorkspace();
  const state = useAnimationState();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [loopOnly, setLoopOnly] = useState(false);
  const [rootOnly, setRootOnly] = useState(false);

  useEffect(() => {
    let alive = true;
    loadCatalog()
      .then((data) => {
        if (alive) setCatalog(data);
      })
      .catch((reason) => {
        if (alive) setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => {
      alive = false;
    };
  }, []);

  const clips = useMemo(
    () =>
      catalog
        ? filterClips(catalog.clips, catalog.rigs, { query, loopOnly, rootOnly })
        : [],
    [catalog, query, loopOnly, rootOnly]
  );
  const groups = useMemo(
    () => (catalog ? groupClipsByRig(clips, catalog.rigs) : []),
    [catalog, clips]
  );

  const select = (clip: CatalogClip) => {
    setFile(TOOL_ID, "animation_source", null);
    void animationEngine.loadCatalogClip(clip);
    toast(t('Animation "{name}" loaded from the catalog.', { name: prettyName(clip.name) }), "ok");
  };

  if (error) {
    return (
      <div className="catalog-notice">
        <p className="anim-error">{error}</p>
        <p className="hint">
          {t("Install it in")} <b>{t("Settings → Animation → Animation catalog")}</b>.{" "}
          {t("In a development checkout, generate it with")}{" "}
          <code>python3 build/vendor-mesh2motion-animations.py</code>.
        </p>
      </div>
    );
  }

  if (!catalog) {
    return (
      <div className="catalog-notice">
        <span className="spinner" /> {t("Loading catalog…")}
      </div>
    );
  }

  const targetLoaded = state.targetBones.length > 0;
  const kind = state.targetKind;
  const compatible =
    kind && kind !== "other" ? compatibleRigs(catalog.rigs, kind) : [];

  return (
    <div className="catalog">
      {!targetLoaded && (
        <div className="catalog-target-warning">
          {t("Load the rigged model above to apply the animations.")}
        </div>
      )}

      {kind && compatible.length > 0 && (
        <div className="catalog-compat-hint">
          {t("Model detected:")} <b>{t(KIND_LABEL[kind])}</b>{" "}
          {t("— recommended: {rigs}.", {
            rigs: compatible.map((rig) => rig.label).join(", "),
          })}
        </div>
      )}

      {kind && compatible.length === 0 && (
        <div className="catalog-compat-warning">
          {t(
            "No catalog animation is compatible with this rig (detected: {kind}). Upload your own animation in the Upload tab or try mapping another type manually.",
            { kind: t(KIND_LABEL[kind]) }
          )}
        </div>
      )}

      <div className="catalog-search">
        <Search size={15} />
        <input
          type="search"
          placeholder={t("Search animation (name, tag, rig)…")}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {query && (
          <button
            type="button"
            className="catalog-clear"
            title={t("Clear search")}
            onClick={() => setQuery("")}
          >
            ×
          </button>
        )}
      </div>

      <div className="catalog-toolbar">
        <button
          type="button"
          className={`chip${loopOnly ? " active" : ""}`}
          aria-pressed={loopOnly}
          onClick={() => setLoopOnly((value) => !value)}
        >
          Loop
        </button>
        <button
          type="button"
          className={`chip${rootOnly ? " active" : ""}`}
          aria-pressed={rootOnly}
          onClick={() => setRootOnly((value) => !value)}
        >
          Root motion
        </button>
        <span className="catalog-count">
          {t("{shown} of {total}", { shown: clips.length, total: catalog.clips.length })}
        </span>
      </div>

      {groups.map((group) => {
        const recommended = !!kind && RIG_KIND[group.id] === kind;
        return (
        <Collapsible
          key={group.id}
          title={recommended ? t("{label} · recommended", { label: group.label }) : group.label}
          badge={<span className="catalog-group-count">{group.clips.length}</span>}
          defaultOpen
        >
          <div className="catalog-grid">
            {group.clips.map((clip) => {
              const selected =
                (state.sourceKind === "catalog" && state.catalogKey === clip.id) ||
                state.sourceUrl === clip.url;
              return (
                <button
                  key={clip.id}
                  type="button"
                  className={`asset-card catalog-card${selected ? " active" : ""}`}
                  onClick={() => select(clip)}
                  title={`${prettyName(clip.name)} · ${durationLabel(clip)}`}
                >
                  <span className="asset-thumb media">
                    <img
                      src={clip.thumbnail}
                      alt=""
                      loading="lazy"
                      draggable={false}
                    />
                  </span>
                  <span className="catalog-card-name">{prettyName(clip.name)}</span>
                  <span className="catalog-card-meta">
                    {durationLabel(clip)}
                    {clip.loop ? " · loop" : ""}
                    {clip.rootMotion ? " · root" : ""}
                  </span>
                </button>
              );
            })}
          </div>
        </Collapsible>
        );
      })}

      {clips.length === 0 && (
        <p className="hint" style={{ padding: "8px 4px" }}>
          {query
            ? t("No animation found for “{query}”.", { query })
            : t("No animation found with the current filters.")}
        </p>
      )}
    </div>
  );
}
