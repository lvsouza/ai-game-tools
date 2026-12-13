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
import { Collapsible } from "./AdvancedSettings";
import { IconSearch } from "./icons";

const TOOL_ID = "animation.create";

/** Catálogo pesquisável de animações prontas (Mesh2Motion, CC0). */
export function AnimationCatalog() {
  const { setFile, toast } = useWorkspace();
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
    toast(`Animação "${prettyName(clip.name)}" carregada do catálogo.`, "ok");
  };

  if (error) {
    return (
      <div className="catalog-notice">
        <p className="anim-error">{error}</p>
        <p className="hint">
          Gere o catálogo com <code>python3 build/vendor-mesh2motion-animations.py</code>.
        </p>
      </div>
    );
  }

  if (!catalog) {
    return (
      <div className="catalog-notice">
        <span className="spinner" /> Carregando catálogo…
      </div>
    );
  }

  const targetLoaded = state.targetBones.length > 0;

  return (
    <div className="catalog">
      {!targetLoaded && (
        <div className="catalog-target-warning">
          Carregue o modelo rigado acima para aplicar as animações.
        </div>
      )}

      <div className="catalog-search">
        <IconSearch size={15} />
        <input
          type="search"
          placeholder="Buscar animação (nome, tag, rig)…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {query && (
          <button
            type="button"
            className="catalog-clear"
            title="Limpar busca"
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
          {clips.length} de {catalog.clips.length}
        </span>
      </div>

      {groups.map((group) => (
        <Collapsible
          key={group.id}
          title={group.label}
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
      ))}

      {clips.length === 0 && (
        <p className="hint" style={{ padding: "8px 4px" }}>
          {query
            ? `Nenhuma animação encontrada para “${query}”.`
            : "Nenhuma animação encontrada com os filtros atuais."}
        </p>
      )}
    </div>
  );
}
