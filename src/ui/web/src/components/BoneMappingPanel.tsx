import { useEffect, useMemo, useState } from "react";
import { animationEngine, slotForBone, type BoneInfo, type MappingIssue } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";
import { api, type BonePreset } from "../api/client";
import { useWorkspace } from "../state/store";
import { IconEye, IconRefresh, IconTrash } from "./icons";
import { Tabs } from "./FormControls";

function orderBoneInfo(info: BoneInfo[]): BoneInfo[] {
  const names = new Set(info.map((bone) => bone.name));
  const children = new Map<string | null, BoneInfo[]>();
  for (const bone of info) {
    const parent = bone.parent && names.has(bone.parent) ? bone.parent : null;
    const list = children.get(parent) || [];
    list.push(bone);
    children.set(parent, list);
  }
  for (const list of children.values()) {
    list.sort((a, b) => a.name.localeCompare(b.name));
  }
  const result: BoneInfo[] = [];
  const visited = new Set<string>();
  const visit = (parent: string | null) => {
    for (const bone of children.get(parent) || []) {
      if (visited.has(bone.name)) continue;
      visited.add(bone.name);
      result.push(bone);
      visit(bone.name);
    }
  };
  visit(null);
  for (const bone of info) {
    if (!visited.has(bone.name)) result.push(bone);
  }
  return result;
}

function matchFilter(bone: BoneInfo, query: string): boolean {
  if (!query) return true;
  const text = `${bone.name} ${bone.slot || ""}`.toLowerCase();
  return text.includes(query);
}

/**
 * Source→target mapping editor. Lists both hierarchies, allows selection in
 * the viewport, validates conflicts and applies presets.
 */
export function BoneMappingPanel() {
  const state = useAnimationState();
  const { toast, t } = useWorkspace();
  const [presets, setPresets] = useState<BonePreset[]>([]);
  const [presetName, setPresetName] = useState("");
  const [tab, setTab] = useState<"source" | "target">("source");
  const [filter, setFilter] = useState("");
  const [saving, setSaving] = useState(false);

  const loadPresets = async () => {
    try {
      setPresets(await api.listBonePresets());
    } catch {
      /* optional */
    }
  };

  useEffect(() => {
    void loadPresets();
  }, []);

  useEffect(() => () => {
    animationEngine.highlightTargetBone(null);
    animationEngine.highlightSourceBone(null);
  }, []);

  const mapping = state.mapping;
  const mappedCount = Object.keys(mapping).length;
  const query = filter.trim().toLowerCase();

  const sourceOrder = useMemo(
    () => orderBoneInfo(state.sourceBoneInfo).filter((bone) => matchFilter(bone, query)),
    [state.sourceBoneInfo, query]
  );
  const targetOrder = useMemo(
    () => orderBoneInfo(state.targetBoneInfo).filter((bone) => matchFilter(bone, query)),
    [state.targetBoneInfo, query]
  );
  const targetUsedBy = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const [source, target] of Object.entries(mapping)) {
      const list = map.get(target) || [];
      list.push(source);
      map.set(target, list);
    }
    return map;
  }, [mapping]);
  const animatedSources = useMemo(
    () => state.sourceBoneInfo.filter((bone) => bone.animated),
    [state.sourceBoneInfo]
  );
  const mappedAnimated = animatedSources.filter((bone) => mapping[bone.name]).length;
  const sortedPresets = useMemo(() => {
    const targetName = state.targetName || "";
    const sourceName = state.sourceName || "";
    const score = (preset: BonePreset) =>
      (preset.targetSkeleton === targetName ? 2 : 0) +
      (preset.sourceSkeleton === sourceName ? 1 : 0);
    return [...presets].sort((a, b) => score(b) - score(a) || a.name.localeCompare(b.name));
  }, [presets, state.targetName, state.sourceName]);

  if (state.sourceBones.length === 0) {
    return (
      <p className="hint">
        {t(
          "Upload a source animation to map the bones. If the rig already has clips, you can export them without mapping."
        )}
      </p>
    );
  }

  const savePreset = async () => {
    if (mappedCount === 0) {
      toast(t("Map at least one bone before saving."), "error");
      return;
    }
    setSaving(true);
    try {
      const saved = await api.saveBonePreset({
        id: "",
        name: presetName || `${state.targetName || "rig"} → ${state.sourceName || "anim"}`,
        targetSkeleton: state.targetName || "",
        sourceSkeleton: state.sourceName || "",
        map: mapping,
      });
      setPresetName("");
      await loadPresets();
      toast(t('Preset "{name}" saved to the workspace.', { name: saved.name }), "ok");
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
      toast(t('Preset "{name}" removed.', { name }), "info");
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), "error");
    }
  };

  const selectIssue = (issue: MappingIssue) => {
    animationEngine.selectSourceBone(issue.source);
    if (issue.target) animationEngine.highlightTargetBone(issue.target);
  };

  const selectedSource = state.selectedSourceBone;
  const selectedTarget = state.selectedTargetBone;
  const activeBoneCount = tab === "source" ? sourceOrder.length : targetOrder.length;

  return (
    <div className="bone-map">
      <div className="bone-map-head">
        <span className="section-title">{t("Bone mapping")}</span>
        <span className="bone-map-count">
          {mappedCount}/{state.sourceBones.length}
          {animatedSources.length > 0
            ? ` · ${t("animated {mapped}/{total}", {
                mapped: mappedAnimated,
                total: animatedSources.length,
              })}`
            : ""}
        </span>
      </div>

      <div className="bone-map-actions">
        <button
          type="button"
          className="btn subtle small"
          onClick={() => animationEngine.applyAutoMap()}
          title={t("Suggests matches by name/category")}
        >
          <IconRefresh size={13} /> {t("Names")}
        </button>
        <button
          type="button"
          className="btn subtle small"
          onClick={() => animationEngine.applyPositionMap()}
          title={t("Suggests matches by position/hierarchy (generic rigs)")}
        >
          <IconRefresh size={13} /> {t("Position")}
        </button>
        <button
          type="button"
          className="btn subtle small"
          onClick={() => {
            animationEngine.setMappingPreset({});
            animationEngine.highlightTargetBone(null);
            animationEngine.highlightSourceBone(null);
          }}
        >
          {t("Clear")}
        </button>
      </div>

      <p className="hint bone-map-hint">
        {t(
          "Select a source bone and then a target bone (in the list or by clicking the viewport). Shift+click in the viewport selects a source bone."
        )}
      </p>

      <div className="bone-map-selection">
        <div>
          <span>{t("Source")}</span>
          <strong title={selectedSource || undefined}>{selectedSource || "—"}</strong>
        </div>
        <div>
          <span>{t("Target")}</span>
          <strong title={selectedTarget || undefined}>{selectedTarget || "—"}</strong>
        </div>
        <div className="bone-map-selection-actions">
          <button
            type="button"
            className="btn subtle small"
            disabled={!selectedSource || !selectedTarget}
            onClick={() => {
              if (selectedSource && selectedTarget) {
                animationEngine.setMapping(selectedSource, selectedTarget);
              }
            }}
          >
            {t("Map")}
          </button>
          <button
            type="button"
            className="btn subtle small"
            disabled={!selectedSource || !mapping[selectedSource]}
            onClick={() => selectedSource && animationEngine.setMapping(selectedSource, "")}
          >
            {t("Unmap")}
          </button>
        </div>
      </div>

      {state.mappingIssues.length > 0 && (
        <div className="bone-map-issues">
          {state.mappingIssues.map((issue, index) => (
            <button
              key={`${issue.kind}-${issue.source}-${index}`}
              type="button"
              className="bone-map-issue"
              onClick={() => selectIssue(issue)}
              title={issue.message}
            >
              {issue.message}
            </button>
          ))}
        </div>
      )}

      <Tabs
        tabs={[
          { id: "source", label: t("Source ({count})", { count: state.sourceBones.length }) },
          { id: "target", label: t("Target ({count})", { count: state.targetBones.length }) },
        ]}
        value={tab}
        onChange={setTab}
        ariaLabel={t("Mapping side")}
      />

      <input
        type="text"
        className="bone-map-search"
        placeholder={
          tab === "source" ? t("Filter source bones…") : t("Filter target bones…")
        }
        value={filter}
        onChange={(event) => setFilter(event.target.value)}
      />

      <div className="bone-map-list">
        {activeBoneCount === 0 && (
          <p className="hint">
            {query ? t("No bone found for the filter.") : t("No bone available.")}
          </p>
        )}
        {tab === "source" &&
          sourceOrder.map((bone) => {
            const slot = bone.slot || slotForBone(bone.name);
            const mappedTarget = mapping[bone.name];
            const selected = selectedSource === bone.name;
            return (
              <div
                key={bone.name}
                className={`bone-map-row${selected ? " active" : ""}${bone.animated ? "" : " no-track"}`}
                style={{ paddingLeft: `${Math.min(bone.depth, 10) * 10}px` }}
              >
                <button
                  type="button"
                  className="bone-map-pick"
                  onClick={() => animationEngine.selectSourceBone(bone.name)}
                  title={t(
                    bone.animated
                      ? "{name} · has tracks in the animation"
                      : "{name} · no tracks in the animation",
                    { name: bone.name }
                  )}
                >
                  <span className="bone-map-name">{bone.name}</span>
                  <span className="bone-map-meta">
                    <span className={`bone-map-dot${bone.animated ? " animated" : ""}`} />
                    {bone.animated ? t("clip") : t("no track")}
                    {slot ? ` · ${slot}` : ""}
                  </span>
                </button>
                <select
                  className="bone-map-select"
                  value={mappedTarget || ""}
                  onClick={(event) => event.stopPropagation()}
                  onChange={(event) => animationEngine.setMapping(bone.name, event.target.value)}
                  title={t("Target bone for this source bone")}
                >
                  <option value="">{t("— don't use —")}</option>
                  {state.targetBones.map((target) => (
                    <option key={target} value={target}>
                      {target}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="icon-btn bone-map-eye"
                  title={t("Highlight this bone in the viewport")}
                  onClick={() => {
                    animationEngine.selectSourceBone(bone.name);
                    animationEngine.highlightTargetBone(mappedTarget || null);
                  }}
                >
                  <IconEye size={13} />
                </button>
              </div>
            );
          })}
        {tab === "target" &&
          targetOrder.map((bone) => {
            const slot = bone.slot || slotForBone(bone.name);
            const sources = targetUsedBy.get(bone.name) || [];
            const selected = selectedTarget === bone.name;
            return (
              <div
                key={bone.name}
                className={`bone-map-row target${selected ? " active" : ""}${sources.length ? " used" : ""}`}
                style={{ paddingLeft: `${Math.min(bone.depth, 10) * 10}px` }}
              >
                <button
                  type="button"
                  className="bone-map-pick"
                  onClick={() => {
                    if (selectedSource) {
                      animationEngine.setMapping(selectedSource, bone.name);
                    } else {
                      animationEngine.selectTargetBone(bone.name);
                    }
                  }}
                  title={
                    selectedSource
                      ? t("Map {source} → {target}", {
                          source: selectedSource,
                          target: bone.name,
                        })
                      : t("Select target {name}", { name: bone.name })
                  }
                >
                  <span className="bone-map-name">{bone.name}</span>
                  <span className="bone-map-meta">
                    {slot ? `${slot} · ` : ""}
                    {sources.length ? `← ${sources.join(", ")}` : t("free")}
                  </span>
                </button>
                <span className="bone-map-target-state">
                  {sources.length ? t("used") : t("free")}
                </span>
                <button
                  type="button"
                  className="icon-btn bone-map-eye"
                  title={t("Highlight this bone in the viewport")}
                  onClick={() => animationEngine.selectTargetBone(bone.name)}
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
            placeholder={t("Preset name")}
            value={presetName}
            onChange={(event) => setPresetName(event.target.value)}
          />
          <button
            type="button"
            className="btn subtle small"
            onClick={savePreset}
            disabled={saving}
          >
            {saving ? t("Saving…") : t("Save")}
          </button>
        </div>
        {presets.length > 0 && (
          <div className="preset-list">
            <select
              onChange={(event) => {
                const preset = sortedPresets.find((item) => item.id === event.target.value);
                if (preset) {
                  animationEngine.setMappingPreset(preset.map);
                  toast(t('Preset "{name}" applied.', { name: preset.name }), "ok");
                }
              }}
              value=""
              title={t("Presets compatible with the current rig appear first")}
            >
              <option value="">{t("Load preset…")}</option>
              {sortedPresets.map((preset) => {
                const compatible =
                  preset.targetSkeleton === (state.targetName || "") ||
                  preset.sourceSkeleton === (state.sourceName || "");
                return (
                  <option key={preset.id} value={preset.id}>
                    {preset.name}
                    {compatible ? ` · ${t("compatible")}` : ""}
                  </option>
                );
              })}
            </select>
            {sortedPresets.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="icon-btn"
                title={t("Delete {name}", { name: preset.name })}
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
