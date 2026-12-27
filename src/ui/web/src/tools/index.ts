import type { ComponentType } from "react";
import { SpeakTool } from "./SpeakTool";
import { MusicTool } from "./MusicTool";
import { SoundEffectTool } from "./SoundEffectTool";
import { AudioEditorTool } from "./AudioEditorTool";
import { ImageCreateTool } from "./ImageCreateTool";
import { ImageEditTool } from "./ImageEditTool";
import { BackgroundTool } from "./BackgroundTool";
import { Model3DTool } from "./Model3DTool";
import { Model3DShapeTool } from "./Model3DShapeTool";
import { Model3DTextureTool } from "./Model3DTextureTool";
import { MeshCleanupTool } from "./MeshCleanupTool";
import { MeshPostprocessTool } from "./MeshPostprocessTool";
import { ReattachTool } from "./ReattachTool";
import { RetopoTool } from "./RetopoTool";
import { InspectTool } from "./InspectTool";
import { MeshLodTool } from "./MeshLodTool";
import { AnimationRetargetTool } from "./AnimationRetargetTool";
import { ArdyTool } from "./ArdyTool";
import { RigTool } from "./RigTool";
import { AnimationTool } from "./AnimationTool";
import { ManualRigTool } from "./ManualRigTool";
import { VegetationTool } from "./VegetationTool";
import { CharacterTool } from "./CharacterTool";

/** Maps tool ids (tools.json) to their dedicated screen component. */
export const TOOL_COMPONENTS: Record<string, ComponentType> = {
  "audio.speak": SpeakTool,
  "audio.music": MusicTool,
  "audio.effect": SoundEffectTool,
  "audio.editor": AudioEditorTool,
  "image.create": ImageCreateTool,
  "image.edit": ImageEditTool,
  "model3d.background": BackgroundTool,
  "model3d.create": Model3DTool,
  "model3d.shape": Model3DShapeTool,
  "model3d.texture": Model3DTextureTool,
  "mesh.cleanup": MeshCleanupTool,
  "mesh.postprocess": MeshPostprocessTool,
  "mesh.reattach": ReattachTool,
  "mesh.retopo": RetopoTool,
  "mesh.inspect": InspectTool,
  "mesh.lod": MeshLodTool,
  "animation.retarget": AnimationRetargetTool,
  "animation.ardy": ArdyTool,
  "rig.create": RigTool,
  "animation.create": AnimationTool,
  "rig.manual": ManualRigTool,
  "vegetation.create": VegetationTool,
  "character.create": CharacterTool,
};
