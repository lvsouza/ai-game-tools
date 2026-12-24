# ardy - input

## Target model

The target must be a **rigged** model with an armature:

- `.glb` / `.gltf` (preferred), `.fbx`;
- produced by `rig create` / `rig manual`, or any humanoid rig from your DCC.

The ARDY skeleton (SOMA 30/77 joints) is mapped onto the target with the same
matching code used by `animation create`:

- `--map auto` (default): bone names first, then bone positions;
- `--map names`: only matching bone names;
- `--map position`: geometric matching (works with arbitrary rigs);
- `--bone-map Hips=bone_0,Spine=bone_1`: manual pairs override everything;
- `--mode retarget` compensates the rest pose (recommended); `simple` copies
  rotations for compatible rigs;
- `--root-motion` transfers the root translation (on by default).

## Prompt

Short, physical descriptions work best:

- locomotion: `A person walks forward.` / `A person runs and stops.`
- gestures: `A person waves with the right hand.`
- combat/dance: `A person does a victory dance.`
- style: `A person limps slowly to the left.`

The model was trained on realistic motion: cartoon exaggeration is not
supported, and it does not know about scene objects.

## Constraints (optional)

The default prompt duration cap is 10 s, matching ARDY's rolling context
window, and can be raised (up to 60 s) with `--max-prompt-seconds`; longer
prompts are generated autoregressively. An ARDY constraint list (JSON) can pin poses in time. Each entry has a `type`:

- `root2d`: ground-plane waypoints + optional heading;
- `fullbody`: full-body keyframe (local joint rotations + root position);
- `left-hand`/`right-hand`/`left-foot`/`right-foot`: end-effector targets.

The web timeline writes these files for you; they can also be authored by hand
or exported from the upstream demo. Editor pose markers may add a `position`
(model-local Y-up) and `rotation` (world quaternion delta) to override the
captured hand/foot/full-body target used for the next generation.
