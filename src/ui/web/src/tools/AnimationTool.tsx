import { useEffect, useState } from "react";
import { useWorkspace, useTool } from "../state/store";
import { FormSection } from "../components/ToolShell";
import { FieldRenderer } from "../components/FieldRenderer";
import { Tabs } from "../components/FormControls";
import { UploadArea } from "../components/UploadArea";
import { CanvasSourceButton } from "../components/CanvasSourceButton";
import { BoneMappingPanel } from "../components/BoneMappingPanel";
import { AnimationModelPanel } from "../components/AnimationModelPanel";
import { AnimationCatalog } from "../components/AnimationCatalog";
import { animationEngine, type RetargetMode } from "../animation/engine";
import { useAnimationState } from "../animation/useAnimation";

const TOOL_ID = "animation.create";
type SourceTab = "upload" | "catalog";

/**
 * Animation — client-side editor with two source tabs: upload of an animated
 * file or a catalog of ready-made animations (Mesh2Motion). The preview is live
 * in the viewport; the result is exported as GLB.
 */
export function AnimationTool() {
  const tool = useTool(TOOL_ID);
  const { getFile, getValue, setValue, t } = useWorkspace();
  const state = useAnimationState();
  const [tab, setTab] = useState<SourceTab>("upload");
  const toolId = tool?.id ?? TOOL_ID;
  const targetMeta = getFile(toolId, "target");
  const sourceMeta = getFile(toolId, "animation_source");
  const targetUrl = targetMeta?.blobUrl;
  const sourceUrl = sourceMeta?.blobUrl;

  useEffect(() => {
    if (targetUrl && targetUrl !== state.targetUrl) {
      void animationEngine.loadTarget(targetUrl, targetMeta?.name || "rig");
    }
    if (!targetMeta && state.targetUrl) animationEngine.clearTarget();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetUrl, state.targetUrl]);

  useEffect(() => {
    if (sourceUrl && sourceUrl !== state.sourceUrl) {
      void animationEngine.loadSource(sourceUrl, sourceMeta?.name || "anim", {
        kind: "upload",
      });
    }
    if (!sourceMeta && state.sourceUrl && state.sourceKind === "upload") {
      animationEngine.clearSource();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceUrl, state.sourceUrl, state.sourceKind]);

  const retargetModeValue = String(getValue(toolId, "retarget_mode") || "retarget");
  const rootMotionValue = getValue(toolId, "root_motion") !== false;

  useEffect(() => {
    const mode = (retargetModeValue as RetargetMode) || "retarget";
    if (mode !== animationEngine.getState().mode) animationEngine.setMode(mode);
    if (rootMotionValue !== animationEngine.getState().rootMotion) {
      animationEngine.setRootMotion(rootMotionValue);
    }
  }, [retargetModeValue, rootMotionValue]);

  if (!tool) return null;
  const fields = Object.fromEntries(tool.fields.map((field) => [field.name, field]));
  const selectedCount = state.clips.filter((clip) => clip.selected).length;

  return (
    <>
      <UploadArea toolId={tool.id} field={fields.target} label={t("Rigged model")} />
      <CanvasSourceButton toolId={tool.id} field={fields.target} types={["model"]} />

      <Tabs
        tabs={[
          { id: "upload", label: "Upload" },
          { id: "catalog", label: t("Catalog") },
        ]}
        value={tab}
        onChange={setTab}
        ariaLabel={t("Animation source")}
      />

      {tab === "upload" ? (
        <>
          <UploadArea
            toolId={tool.id}
            field={fields.animation_source}
            label={t("Animation (GLB/GLTF/FBX)")}
          />
          <CanvasSourceButton
            toolId={tool.id}
            field={fields.animation_source}
            types={["model"]}
          />
          <p className="hint">
            {t(
              "Send a file with clips (including rigs/animated files made in Mixamo) to apply to the model above. The animation is used on the fly and is not added to the catalog."
            )}
          </p>
        </>
      ) : (
        <AnimationCatalog />
      )}

      {(state.status === "loading" || state.error) && (
        <p className={`hint${state.error ? " anim-error" : ""}`}>
          {state.error || state.message}
        </p>
      )}

      {state.catalogKey && (
        <p className="hint">
          {t("Source: catalog · {name}", { name: state.sourceName ?? "" })}
          {state.sourceRig ? ` (${state.sourceRig})` : ""}
        </p>
      )}

      {state.targetBones.length > 0 && state.sourceBones.length > 0 && (
        <p className={`hint${state.usableClips === 0 ? " anim-error" : ""}`}>
          {state.usableClips === 1
            ? t("Mapping: {bones} bones · {clips} clip with tracks.", {
                bones: state.mappedBones,
                clips: state.usableClips,
              })
            : t("Mapping: {bones} bones · {clips} clips with tracks.", {
                bones: state.mappedBones,
                clips: state.usableClips,
              })}
          {state.mappingSource === "position"
            ? ` ${t("Auto-mapping by position applied — review in the panel.")}`
            : state.mappingSource === "hybrid"
              ? ` ${t("Auto-mapping completed by position — review in the panel.")}`
              : ""}
          {state.usableClips === 0
            ? ` ${t("No track generated: use Names/Position or map manually.")}`
            : ""}
        </p>
      )}

      {state.targetBones.length > 0 && (
        <FormSection title="Retarget">
          <FieldRenderer
            field={fields.retarget_mode}
            value={getValue(tool.id, "retarget_mode")}
            onChange={(value) => {
              setValue(tool.id, "retarget_mode", value);
              animationEngine.setMode((value as RetargetMode) || "retarget");
            }}
          />
          <FieldRenderer
            field={fields.root_motion}
            value={getValue(tool.id, "root_motion")}
            onChange={(value) => {
              setValue(tool.id, "root_motion", value);
              animationEngine.setRootMotion(value === true);
            }}
          />
        </FormSection>
      )}

      {state.clips.length > 0 && (
        <FormSection
          title={
            selectedCount === 1
              ? t("Animations (1 selected)")
              : t("Animations ({count} selected)", { count: selectedCount })
          }
        >
          <div className="anim-clip-list">
            {state.clips.map((clip) => (
              <div
                key={clip.key}
                className={`anim-clip-row${clip.key === state.activeClip ? " active" : ""}`}
              >
                <input
                  type="checkbox"
                  checked={clip.selected}
                  onChange={() => animationEngine.toggleClip(clip.key)}
                  title={t("Include in preview and export")}
                />
                <button
                  type="button"
                  className="anim-clip-name"
                  onClick={() => animationEngine.setActiveClip(clip.key)}
                  title={t("Preview this clip")}
                >
                  {clip.name}
                </button>
                <span className="anim-clip-origin">
                  {clip.origin === "source" ? t("source") : "rig"}
                </span>
                <span className="anim-clip-duration">{clip.duration.toFixed(2)}s</span>
              </div>
            ))}
          </div>
        </FormSection>
      )}

      <AnimationModelPanel />
      <BoneMappingPanel />
    </>
  );
}
