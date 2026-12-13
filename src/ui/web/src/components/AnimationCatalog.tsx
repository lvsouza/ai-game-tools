import { useEffect, useMemo, useState } from "react";
import {
  catalogTags,
  durationLabel,
  filterClips,
  loadCatalog,
  prettyName,
  type Catalog,
  type CatalogClip,
} from "../animation/catalog";
import { animationEngine } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { useWorkspace } from "../state/store";
import { IconSearch } from "./icons";

const TOOL_ID = "animation.create";
const PAGE_SIZE = 30;

interface AnimationCatalogProps {
  /** Chamado quando não há modelo rigado e o usuário quer ir para a aba Upload. */
  onNeedTarget: () => void;
}

/** Catálogo pesquisável de animações prontas (Mesh2Motion, CC0). */
export function AnimationCatalog({ onNeedTarget }: AnimationCatalogProps) {
  const { setFile, toast } = useWorkspace();
  const state = useAnimationState();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [rig, setRig] = useState("all");
  const [tag, setTag] = useState("all");
  const [loopOnly, setLoopOnly] = useState(false);
  const [rootOnly, setRootOnly] = useState(false);
  const [limit, setLimit] = useState(PAGE_SIZE);

  useEffect(() => {
    setLimit(PAGE_SIZE);
  }, [query, rig, tag, loopOnly, rootOnly]);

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

  const rigLabels = useMemo(
    () => new Map((catalog?.rigs || []).map((item) => [item.id, item.label])),
    [catalog]
  );
  const tags = useMemo(() => (catalog ? catalogTags(catalog.clips) : []), [catalog]);
  const clips = useMemo(
    () =>
      catalog
        ? filterClips(catalog.clips, catalog.rigs, {
            query,
            rig,
            tag,
            loopOnly,
            rootOnly,
          })
        : [],
    [catalog, query, rig, tag, loopOnly, rootOnly]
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
          <span>Carregue um modelo rigado para aplicar as animações.</span>
          <button type="button" className="btn subtle small" onClick={onNeedTarget}>
            Ir para Upload
          </button>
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

      <div className="catalog-filters">
        <select value={rig} onChange={(event) => setRig(event.target.value)}>
          <option value="all">Todos os rigs</option>
          {catalog.rigs.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label} ({item.count})
            </option>
          ))}
        </select>
        <select value={tag} onChange={(event) => setTag(event.target.value)}>
          <option value="all">Todas as tags</option>
          {tags.map((item) => (
            <option key={item.tag} value={item.tag}>
              {item.tag} ({item.count})
            </option>
          ))}
        </select>
      </div>

      <div className="catalog-toggles">
        <label>
          <input
            type="checkbox"
            checked={loopOnly}
            onChange={(event) => setLoopOnly(event.target.checked)}
          />
          só loop
        </label>
        <label>
          <input
            type="checkbox"
            checked={rootOnly}
            onChange={(event) => setRootOnly(event.target.checked)}
          />
          só root motion
        </label>
        <span className="catalog-count">{clips.length} de {catalog.clips.length}</span>
      </div>

      <div className="catalog-list">
        {clips.slice(0, limit).map((clip) => {
          const selected =
            (state.sourceKind === "catalog" && state.catalogKey === clip.id) ||
            state.sourceUrl === clip.url;
          return (
            <button
              key={clip.id}
              type="button"
              className={`catalog-item${selected ? " active" : ""}`}
              onClick={() => select(clip)}
              title={`${prettyName(clip.name)} · ${rigLabels.get(clip.rig) || clip.rig}`}
            >
              <img
                className="catalog-thumb"
                src={clip.thumbnail}
                alt=""
                loading="lazy"
                draggable={false}
              />
              <span className="catalog-body">
                <span className="catalog-name">{prettyName(clip.name)}</span>
                <span className="catalog-meta">
                  {rigLabels.get(clip.rig) || clip.rig} · {durationLabel(clip)}
                  {clip.loop ? " · loop" : ""}
                  {clip.rootMotion ? " · root" : ""}
                </span>
                {clip.tags.length > 0 && (
                  <span className="catalog-tags">
                    {clip.tags.slice(0, 3).map((item) => (
                      <span key={item} className="catalog-tag">
                        {item}
                      </span>
                    ))}
                  </span>
                )}
              </span>
            </button>
          );
        })}
        {clips.length === 0 && (
          <p className="hint" style={{ padding: "8px 4px" }}>
            Nenhuma animação encontrada para “{query}”.
          </p>
        )}
        {clips.length > limit && (
          <button
            type="button"
            className="btn subtle small catalog-more"
            onClick={() => setLimit((current) => current + PAGE_SIZE)}
          >
            Mostrar mais ({clips.length - limit})
          </button>
        )}
      </div>
    </div>
  );
}
