import { useEffect, useMemo, useState } from "react";
import { animationEngine } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { slotForBone } from "../animation/engine";
import { api, type BonePreset } from "../api/client";
import { useWorkspace } from "../state/store";
import { IconEye, IconRefresh, IconTrash } from "./icons";

/**
 * Correlação de ossos (source→target). Auto-mapeamento por nome/categoria e
 * ajuste manual — essencial para rigs do SkinTokens (ossos `bone_N`).
 */
export function BoneMappingPanel() {
  const state = useAnimationState();
  const { toast } = useWorkspace();
  const [presets, setPresets] = useState<BonePreset[]>([]);
  const [presetName, setPresetName] = useState("");
  const [filter, setFilter] = useState("");
  const [saving, setSaving] = useState(false);

  const loadPresets = async () => {
    try {
      setPresets(await api.listBonePresets());
    } catch {
      /* opcional */
    }
  };

  useEffect(() => {
    void loadPresets();
  }, []);

  useEffect(() => () => animationEngine.highlightTargetBone(null), []);

  const mappedCount = Object.keys(state.mapping).length;
  const sourceBones = useMemo(() => {
    const query = filter.trim().toLowerCase();
    const bones = query
      ? state.sourceBones.filter((bone) => bone.toLowerCase().includes(query))
      : state.sourceBones;
    return [...bones].sort((a, b) => {
      const mapA = state.mapping[a] ? 0 : 1;
      const mapB = state.mapping[b] ? 0 : 1;
      return mapA - mapB || a.localeCompare(b);
    });
  }, [state.sourceBones, state.mapping, filter]);

  if (state.sourceBones.length === 0) {
    return (
      <p className="hint">
        Envie uma animação de origem para correlacionar os ossos. Se o rig já tiver clipes,
        você pode exportá-los sem mapeamento.
      </p>
    );
  }

  const savePreset = async () => {
    if (mappedCount === 0) {
      toast("Mapeie ao menos um osso antes de salvar.", "error");
      return;
    }
    setSaving(true);
    try {
      const saved = await api.saveBonePreset({
        id: "",
        name: presetName || `${state.targetName || "rig"} → ${state.sourceName || "anim"}`,
        targetSkeleton: state.targetName || "",
        sourceSkeleton: state.sourceName || "",
        map: state.mapping,
      });
      setPresetName("");
      await loadPresets();
      toast(`Preset "${saved.name}" salvo no workspace.`, "ok");
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    } finally {
      setSaving(false);
    }
  };

  const deletePreset = async (id: string, name: string) => {
    try {
      await api.deleteBonePreset(id);
      await loadPresets();
      toast(`Preset "${name}" removido.`, "info");
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  };

  return (
    <div className="bone-map">
      <div className="bone-map-head">
        <span className="section-title">Mapeamento de ossos</span>
        <span className="bone-map-count">
          {mappedCount}/{state.sourceBones.length}
        </span>
      </div>

      <div className="bone-map-actions">
        <button
          type="button"
          className="btn subtle small"
          onClick={() => animationEngine.applyAutoMap()}
          title="Sugere correspondências por nome/categoria"
        >
          <IconRefresh size={13} /> Nomes
        </button>
        <button
          type="button"
          className="btn subtle small"
          onClick={() => animationEngine.applyPositionMap()}
          title="Sugere correspondências por posição/hierarquia (rigs genéricos)"
        >
          <IconRefresh size={13} /> Posição
        </button>
        <button
          type="button"
          className="btn subtle small"
          onClick={() => {
            animationEngine.setMappingPreset({});
            animationEngine.highlightTargetBone(null);
          }}
        >
          Limpar
        </button>
      </div>

      {state.mappingSource === "position" && (
        <p className="hint">
          Mapeamento automático por posição aplicado. Revise os ossos e use o olho
          para destacar o destino no viewport.
        </p>
      )}

      <input
        type="text"
        className="bone-map-search"
        placeholder="Filtrar ossos de origem…"
        value={filter}
        onChange={(event) => setFilter(event.target.value)}
      />

      <div className="bone-map-list">
        {sourceBones.map((bone) => {
          const slot = slotForBone(bone);
          const mapped = state.mapping[bone];
          return (
            <div key={bone} className="bone-map-row">
              <div className="bone-map-source" title={bone}>
                <span>{bone}</span>
                {slot && <span className="bone-map-slot">{slot}</span>}
              </div>
              <select
                value={mapped || ""}
                onChange={(event) =>
                  animationEngine.setMapping(bone, event.target.value)
                }
              >
                <option value="">— não usar —</option>
                {state.targetBones.map((target) => (
                  <option key={target} value={target}>
                    {target}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="icon-btn bone-map-eye"
                title="Destacar osso alvo no viewport"
                disabled={!mapped}
                onClick={() => animationEngine.highlightTargetBone(mapped || null)}
              >
                <IconEye size={13} />
              </button>
            </div>
          );
        })}
      </div>

      <div className="bone-map-presets">
        <div className="preset-save-row">
          <input
            type="text"
            placeholder="Nome do preset"
            value={presetName}
            onChange={(event) => setPresetName(event.target.value)}
          />
          <button
            type="button"
            className="btn subtle small"
            onClick={savePreset}
            disabled={saving}
          >
            {saving ? "Salvando…" : "Salvar"}
          </button>
        </div>
        {presets.length > 0 && (
          <div className="preset-list">
            <select
              onChange={(event) => {
                const preset = presets.find((item) => item.id === event.target.value);
                if (preset) {
                  animationEngine.setMappingPreset(preset.map);
                  toast(`Preset "${preset.name}" aplicado.`, "ok");
                }
              }}
              value=""
            >
              <option value="">Carregar preset…</option>
              {presets.map((preset) => (
                <option key={preset.id} value={preset.id}>
                  {preset.name}
                </option>
              ))}
            </select>
            {presets.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="icon-btn"
                title={`Excluir ${preset.name}`}
                onClick={() => void deletePreset(preset.id, preset.name)}
              >
                <IconTrash size={13} />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
