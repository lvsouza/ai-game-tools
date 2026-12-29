# UI and integration standards — AIGameTools

Reference for future implementations (new tools, new capabilities
such as animation, etc.). Every evolution of the interface must follow these standards.

## Studio architecture (4 regions)

`src/ui/web/src/components/StudioLayout.tsx`:

1. **Topbar** — left (creation panel menu + brand/workspace), **central type
   switch** (Audio · Image · 3D · Animation) in a segmented pill with a sliding
   indicator, right (queue/history, settings, assets). The type group
   occupies the center column of the header grid.
2. **ToolRail** — narrow vertical bar that lists **directly all
   ready tools of the active type** (one button per tool, with an exclusive
   icon + name; no categories/flyout/subgroups). Scrolls vertically with a
   thin scrollbar when needed. `Mesh` is in the **3D** type; `Rigging` and
   `Animation` are in the **Animation** type. The active tool is highlighted;
   `Extensions` is at the footer
   when a dependency is missing.
3. **ConfigPanel** (~320px, collapsible) — header with standardized name,
   description in up to 2 lines and tag/link to the source; configuration of the
   active tool with its own scroll (`.config-scroll`), **Generate button fixed at the footer**
4. **Viewport** (flex-1) + **AssetsPanel** (~300px, collapsible)

Global state in `state/store.tsx` (`WorkspaceProvider`): form per
tool (`values`/`files`/`advanced` persist when switching tools),
jobs (2.5s polling), active type (`activeType`), last tool per type
(`aigametools.toolByType` in localStorage), viewport selection
(`selectedJobId`), panel collapse (persisted in the backend via ui-state,
outside the URL). Each job has `label` (tool name) and `title` (friendly name
derived from the prompt/input, with fallback to the label).

### Routes and URL synchronization

- Routing with **`react-router-dom` in library mode** (`BrowserRouter`,
  location/navigation/matchPath hooks).
- Format: `/:typeId/:toolId` (e.g. `/audio/audio.speak`,
  `/3d/model3d.shape`); the selected job uses the query `?jobid=<id>`. `/` and
  invalid routes redirect canonically to the valid type/tool
  (`replace`).
- Switching the **type in the header** changes the path to the remembered tool
  of that type and **preserves the `jobid`/selected job** (the viewport stays on
  the job, even if the active type is another); the form switches to the tool of the type.
- Selecting a job updates the path to the job's type/tool and adds
  `?jobid=...`; clearing the selection removes only the `jobid`.
- A deep link with `jobid` fetches the job directly from the API (doesn't depend
  on in-memory pagination/list); if it no longer exists, the canvas shows the
  **"Job not found"** state with an option to clear the selection.
- `popstate`/back-forward reapplies path + query to the store. Sidebars **do not**
  enter the URL (they remain only in the backend `ui-state`).
- The backend (`_serve_web`) serves `index.html` for known SPA routes
  (`/<type>/<tool>`) without loosening extension/traversal blocks.

## Forms (ConfigPanel)

- **Header**: short/standardized noun `label` in `tools.json`; `ui.tagline`
  describes what the tool does in at most two lines (`.tagline` with
  `line-clamp: 2`); `ui.source` renders an external tag/link (`label` + `url`)
  to the repository, model or company page. `ui.experimental: true` adds an
  **Experimental** badge (quality may vary; e.g. `animation.retarget`).
- **All content below the header scrolls** (`.config-scroll` with
  `overflow-y: auto; min-height: 0;` and children `flex: none`). Never create
  internal scroll inside the form (e.g. accordion body).
- **Generate button fixed at the footer** (`.config-foot`), rendered by
  `ConfigPanel` — tools **do not** render their own button.
- Fields come from `src/lib/tools.json` (`fields`), grouped by
  `group: "primary" | "advanced"`. Advanced ones go in the `AdvancedSettings`
  accordion — **no counters/statistics** and **no raw engine-arguments
  field**: the UI is form-oriented and the Python SDK exposes the same fields
  as keyword arguments. Every useful engine flag has a form field with a
  tooltip (e.g. FLUX has sampler/scheduler/HiRes/Control/VRAM as advanced).
- **Field quality** (mandatory standard for new fields):
  - `tooltip` — technical explanation in PT-BR (info icon accessible via
    hover + keyboard) for fields with a technical name;
  - `datalist` — autocomplete suggestions for free text/number;
  - `optionLabels` — friendly labels for selects (the value sent to the
    backend remains the original); **free text + datalist** instead of select
    when a custom value should remain possible;
  - simple labels in PT-BR, placeholders with real examples;
  - free text + datalist instead of select when a custom value should be
    possible (e.g. Piper's voice).
- Generation action: `useSubmitJob(tool)` → `collectValues()` in
  `tools/shared.ts`. **Empty `required` fields must be blocked in the
  frontend** (`collectValues` records `missing` — don't rely only on the
  server validation; the empty-field `continue` must never skip the
  required check).
- Uploads use `UploadArea` (POST `/api/upload?tool=<id>&field=<name>`, header
  `X-Filename`). The server inspects the actual content and rejects files that
  do not satisfy the field's `accept`/`requires_capabilities`; the UI shows the
  error and never writes the file into the form. Attaching an asset that
  already exists reuses the original file through `POST /api/assets/attach`
  (`{job_id, artifact|field, target_tool?, target_field?}`) instead of copying
  it into `uploads/` again. Every `UploadArea` accepts clipboard paste
  (Ctrl/Cmd+V) of screenshots/images and files copied from the OS; the focused
  or hovered area receives the paste, a single visible file field accepts it
  even without focus, and an already filled field is replaced through the same
  upload/validation flow. Plain-text paste in editable fields is never
  intercepted.
- Capability requirements live in `tools.json` (`requires_capabilities`) and
  are derived from file content (GLB/glTF skins/animations, FBX structure,
  OBJ/PLY, image/audio signatures, JSON). Never trust filenames, MIME types,
  client-supplied tags or stored metadata for compatibility; backend
  validation always re-inspects before queueing.
- The form and the Python SDK are both generated from `tools.json`; the Python
  tool reference (`aigametools help <tool_id>` / `aigametools py --help tool
  <tool_id>`) is generated by the Rust client (`src/cli/src/help.rs`) so every
  field change is reflected automatically in both, 1:1.

## Integration between tools (chains)

Single source of truth: `useArtifactActions(artifact, sourceToolId)` in
`components/ArtifactViews.tsx`. Current map:

| Source (output) | Action | Target (input) |
|---|---|---|
| Image (create/edit/3D preview) | "Edit this image" / "Continue editing…" | `image.edit` → `ref_image` |
| Image (create/edit/3D preview) | "Image to 3D" | `model3d.create` → `image` |
| 3D GLB | "Rig this mesh" | `rig.create` → `input` |
| Rig GLB | "Animate this model" | `animation.create` → `target` |
| GLB (Shape/Texture/Rig/Animation) | "Clean mesh" | `mesh.cleanup` → `mesh` |
| GLB (Shape/Texture/Cleanup/LOD) | "Retopologize" | `mesh.retopo` → `mesh` |
| GLB (Shape/Retopo/Cleanup) | "Repair mesh" | `mesh.postprocess` → `mesh` |
| GLB (Repair/Retopo output) | "Texture this mesh" | `model3d.texture` (mesh mode) → `mesh` |
| GLB (Shape/Texture/Rig/Animation/Character) | "Generate LODs" | `mesh.lod` → `mesh` |
| Rigged GLB (Assets) | (history) | `animation.retarget` (server-side, Animation type) |
| Animation GLB | "Add more animations" | `animation.create` → `target` |
| Speech / Sound Effect | "Use as music reference" | `audio.music` → `reference_audio` |
| Rig GLB / Music WAV | (endpoint — download only) | — |

Rules:

- **The actions always appear** (even with the user already on the target tool);
  the label may adapt ("Continue editing from this").
- The technical flow is always the same: attach the original file by
  reference (`POST /api/assets/attach`) → `setFile` on the target tool →
  switch tool → toast with the destination. Only assets without a known job
  fall back to downloading the blob (`fetch`) and sending it via
  `/api/upload`.
- Action exposure points:
  1. **Viewport floating bar** (`FloatingActions`) — `.va-chain` buttons
     with label, plus zoom/download and the info icon that opens the
     details popover.
  2. **Details popover** (`JobDetailsPopover`, anchored to the bar) — "Send
     to…" section for assets outside the viewport, plus all inputs
     used (prompt, base files with path and preview, referenced jobs) and
     parameters/advanced.
- **"Use from canvas" button** (`CanvasSourceButton`): below the upload in
  tools with a compatible input; **conditional** — appears only if there is an
  artifact of the accepted type in the job selected in the viewport (image for
  Edit/3D, model for Rig).
- **Asset drag & drop**: payload `application/x-aigametools-asset` (JSON:
  `url`, `name`, `type`, `jobId`, `variation`, `capabilities`) is built by
  `utils/assetDrag.ts`. A job card is draggable **only when the job has exactly
  one visible asset**; jobs with multiple assets/variants must not be dragged
  as a whole. Each variant/asset tile in `ArtifactGallery` is draggable
  individually with the exact artifact identity. `UploadArea` accepts the drop
  only after backend validation with `target_tool`/`target_field`; on
  `400` it shows a toast and leaves the form untouched, without breaking the
  drop of regular files.
- Chain actions and `CanvasSourceButton` filter by capability requirements as
  a UX hint, but the backend still re-validates every attachment and job
  submission before queueing.

## Artifact actions and post-processing tools

All catalog tools (`tools.json`) appear directly in the
ToolRail under the corresponding type (`tools.json.types`) — including
`mesh.cleanup`, `mesh.retopo`, `mesh.lod`, `mesh.inspect`, `model3d.background`
and `animation.retarget`. The `useArtifactActions` chains remain as shortcuts in
the viewport/footer (e.g. "Clean mesh", "Retopologize", "Generate LODs", "Rig
this mesh"), but they don't replace the rail entry.

`ui.hidden: true` remains only as an escape for integration aliases without
their own screen; don't use it to hide catalog tools. The client-side
**Animation** tab (`animation.create`) and the server-side **Retarget**
(`animation.retarget`, Blender) are both in the **Animation** type.

## Viewport and canvas system

- Full-bleed dark background (`--viewport`). It is the main work area.
- **Selection rules the viewport**: if there is a selected job (Assets, History,
  queue or `?jobid=`), the viewport renders that job **before** any
  client-side workspace. `AnimationWorkspace` appears only with
  `animation.create` active and no selected job; clicking a
  `ui.client` tool directly in the rail clears the selection, but switching the
  **type in the header** preserves the selected job (there is a "Back to …" button
  when an asset is displayed with the client-side tool active).
- `pickArtifact(job, assetKey)` in `tools/shared.ts` remains the only
  selection rule (selected asset → primary → first).
- **CanvasWorkbench** (`components/canvas/CanvasWorkbench.tsx`) organizes the
  terminal job in three layers:
  1. main stage (`focus`) for the selected asset;
  2. bottom dock of square cards when there are multiple assets, used to
     navigate among all available results (there is no Grid mode).
- **Routing by artifact type**, not by tool ID: image
  (lightbox/comparison), audio (waveform), model (3D viewer with embedded
  animation) and file (card with download). Tool-specific extras
  enter via metadata/context (e.g. comparison), never duplicating the base
  layout in the `Viewport`.
- **Square asset cards**: `ArtifactGallery` + `ArtifactCard`
  (`components/canvas/ArtifactGallery.tsx`) in `1:1` proportion, with role
  badge (`model`, `preview`, `texture`, `normal-map`, `lod`, `audio`, `file`),
  highlighted selection, variation numbering and visual fallback per type. Textures
  use a checkerboard background and `contain`; models use a thumbnail when available;
  audio uses waveform/icon. Only the selected asset (and at most the comparison
  pair) creates 3D context.
- **Artifact roles**: `Artifact.role` is optional and filled on the server from
  the defaults/publication, with client-side fallback for old jobs.
  New output types must declare `role` in `tools.json`/classification to
  appear correctly grouped in cards and comparisons.
- **Before/after comparison**: `A/B` button on the 2D stage and `Compare` group
  in the 3D toolbar. Sources come from `getCompareCandidate` (job input via
  `/api/jobs/:id/inputs/:field` or job referenced by `source_job`).
  - images/textures: draggable curtain with keyboard (`CompareSlider`);
  - models/meshes/LODs/rigs: two GLBs in the same scene, with `Side by side` or
    `A`/`B` toggle and shared camera;
  - incompatible media (e.g. input image → 3D model) don't use the curtain;
    the reference appears as a card/PiP.
- **3D cluster in the corner (never in the center)**: `viewer-corner-cluster` in the
  top-right corner with:
  - **Blender-style orientation gizmo** (`OrientationGizmo`): larger circle
    with clickable `X/Y/Z` and `-X/-Y/-Z` axes; clicking an axis animates the
    camera to the corresponding view, dragging inside the circle orbits, the mouse
    wheel zooms in/out and the center frames the view. Axes facing away become
    more discreet; the gizmo follows the camera in real time without a new
    WebGL context;
  - **vertical rail of small icon-only buttons** below the gizmo
    (`ViewerControlRail` + `RailButton`), with tooltip and active state:
    frame, auto-rotation, projection, shading (`Tx`/`Cl`/`Wire`), grid,
    bones, lighting and A/B comparison; in editable scenes also the
    transformation modes (gizmo/move/rotate/scale, world/local, snap) and
    animation/rig-specific framing/focus actions.
  - The "View" group was removed from all viewers: orthogonal views
    are the sole responsibility of the orientation gizmo. Don't use a
    central `SceneToolbar` over models; it is restricted to the canvas 2D
    controls (`A/B` image comparison).
- **3D viewport preferences** (`viewerPrefs`) live in the user state
  (`ui-state.json`, `viewer` section) and apply to all previews:
  `auto_rotate`, `skeleton`, `grid`, `lighting`, `shading`, `projection`
  (and legacy `wireframe`). The server validates the allowed values. Buttons only
  appear when the capability exists (bones only with a skeleton, animation only with
  clips).
- **3D scenes share setup**: `components/canvas/viewerStage.ts` applies
  lighting, grid, shading/material override and framing; engine lights and grid
  (`rigEngine`, `animation/engine.ts`) are marked with
  `userData.stageLight`/`stageGrid` to obey the same preferences.
- Heights: the stage uses the available space with the dock in flow (without
  overlapping the action bar) and an image cap (`max-height: calc(100vh - 250px)`
  in the work area). The floating action bar keeps at most 2 visible actions; the
  rest go in **More**.
- **Floating action bar**: at most **2 actions** visible; the rest go in the
  **More** button (icon, dropdown above the bar). In narrow viewports the
  buttons become icon-only and the file name disappears, so the bar never leaves
  the screen (container query in `.viewport`).
- Contextual empty state per tool, citing the possible chains; errors,
  canceled, no artifacts and job loading never leave the viewport empty.

### Loading states by asset type

Single source: `components/canvas/LoadingStage.tsx`
(`loadingPresetFor` + `AssetLoadingStage`). The loading has the shape of the final
preview, uses real input when available and is never just a generic spinner.

| Context | Loading visual |
|---|---|
| `audio.speak` / `audio.music` / `audio.effect` | Waveform skeleton in the player format (`speak` with speech pulses, `effect` irregular, `music` with rhythmic grid/layers). |
| `image.create` | Square stage with blurred color/image blobs that gain focus/sharpness in a loop; grid of skeleton cards in batches. |
| `image.edit` / `model3d.background` | Real original image (`ref_image`/input) on the stage with a comparison line sweeping in a loop; the "after" side receives blur/contrast/color. Abstract fallback if the input doesn't load. |
| `model3d.create` | 3D stage with grid, orbital camera and procedural wireframe/points assembling with a scan plane. |
| `model3d.shape` | Image reference in PiP + procedural 3D silhouette extruding; blurred/scan image. |
| `model3d.texture` | Source shape/model (when available) with texture/light sweep; fallback in a square checkerboard card being "painted". |
| `mesh.cleanup` | Original mesh on the 3D canvas with scan plane/wave and outlines being visually closed. |
| `mesh.retopo` | Original mesh with a quad grid being redrawn over the surface. |
| `mesh.postprocess` | Original mesh with defects highlighted and patched by a sweep. |
| `mesh.lod` | Original mesh with rings/progressive simplification stages (LOD). |
| `rig.create` / `rig.manual` | Original model on the 3D canvas, desaturated, with skeleton/joints being drawn and a weight heatmap by sweep. |
| `animation.create` / `animation.retarget` | Target model with skeleton/source ghost, mini-timeline and motion trail. |
| File/generic | Neutral skeleton card in the file preview format. |

Mandatory rules:

- `queued`: resting/slow-pulse skeleton with the text "Queued"; `running`:
  active animation with the real job message. Don't show a fictitious percentage;
  real progress only if the backend exposes `progress` in the snapshot.
- Transition to the result with a short crossfade keeping dimensions; error or
  cancellation stops the animation and falls into `JobStatusPanel`.
- Respect `prefers-reduced-motion`: static version of the skeleton + status
  text; accessibility with `role="status"`/`aria-live="polite"`.
- Performance: 2D effects in CSS/SVG; the 3D effect uses at most one
  lightweight canvas/existing renderer; never create WebGL per card.
- The loading screen doesn't block cancellation in the queue/topbar or navigation.
- A new tool must choose a `LoadingPresetId` (or `file` fallback) and,
  if needed, define which real inputs feed the loading.
- While a generation runs, always show the elapsed time (`ElapsedTime`,
  clock + `m:ss`) wherever the job appears: loading stage, queue rows,
  status badge, asset cards and details. It never shows a fictitious
  percentage — only real elapsed time.
- Icons come from **`lucide-react`** (direct imports in each component).
  There is no local SVG icon catalog; pick the icon that best represents
  the action (e.g. `Bell` for the queue/history popover, `Eraser` to clear
  a form, `CircleX` to cancel a job).

## Queue and history (UI + Python scripts)

- **Single popover** opened by an **icon-only button** in the Topbar (bell +
  badge with the total active jobs and downloads). No separate drawer and no
  text on the button — standard: **popover > drawer** for transient overlays.
- Groups inside the popover:
  1. **"Downloads"** — dependency operations (parallel, shown first) with
     progress, Pause/Resume and Cancel; it does not block generations.
  2. **"Queue"** — visible only when there are running/waiting jobs
     (rows with cancel).
  3. **"History"** — terminal jobs, **paginated on the server**:
     `GET /api/jobs?limit=10&offset=N&terminal=1` → `{jobs, total}`; the
     "See more" button loads the next page and disappears at `offset >= total`.
- Without params, `GET /api/jobs` keeps returning the full list (compat).
- Global polling continues every 2.5s (badges, tool rail, assets) — pagination
  is only for the popover history.
- Clicking an item loads the result in the viewport and closes the popover; generation
  never blocks navigation.
- **Python scripts participating in the same queue**: every tool call made by
  a script (`aigametools py`) posts to `/api/jobs` and appears in real time in
  the UI's History/Assets; `aigametools.download` and `-o` materialize the
  resulting files on the host. Details: `aigametools help queue`.

## Assets panel

- Collapse/expand **only through the header** (`Library`, persisted state).
  With the panel collapsed there is no side re-open strip; the header toggle
  expands it again. The same applies to the creation panel (hamburger toggle).
- Only the **asset grid** (no tabs). Details are in the popover
  opened by the info icon in the viewport's bottom bar, for every terminal job
  (including error/canceled/no artifacts).
- **Server-side pagination**: `GET /api/assets?limit=10&offset=N&filter=...&favorites=0|1`
  returns `{jobs, total}` already filtered/paginated (one card per job, including the
  hidden internal artifacts and the media/file fallback rule). The grid
  loads the first 10 and uses `IntersectionObserver` to fetch +10 on scroll;
  changing filter/Favorites restarts pagination.
- Thumbnail grid with filters by type; selected card highlighted and
  reflected in the viewport. Each card represents a job; the main name uses
  `artifact.title` of the highlighted asset when local naming is active,
  with fallback to `job.title` (previous behavior), keeping the real filename
  (`artifact.name`) as subtitle/detail.
- **Local AI names**: `job.title` (natural human-readable title in the input
  language) appears in queue/history/details and `artifact.title` (asset title)
  in players, model/image selectors and asset details. `artifact.name` remains
  the snake_case filename (`<asset_slug>.<ext>` for named media assets;
  internal files such as thumbnails, `lods.json` and `*.report.json` don't
  receive a generated name).
- Assets are media only (`image`/`audio`/`model`). The card counter and the
  Assets grid consider only these artifacts; `type: "file"` files and
  JSONs/metadata neither count nor appear there. The viewport shows the media
  artifacts, or - for report-only tools (`mesh.inspect`) - the non-internal
  files they published (JSON reports render in the JSON viewer). Jobs with
  nothing to show open the "No artifacts" state (never a blank screen).
- **Internal files** (JSONs/metadata, `.report.json`, `lods.json`,
  thumbnails/previews, pipeline intermediates and pre-processed reference
  images, marked with `"internal": true` in `tools.json` - or detected
  automatically as `.json`/preview images for legacy jobs without the flag)
  don't appear in any filter/card of the Assets grid and don't count in the
  card's quantity chip; they remain accessible for download in the "Internal
  files" section of the job details popover. The explicit `internal` sent by
  the server wins over the extension heuristic.
- Details popover: status, file/path, tool, dates, duration,
  format, size, all inputs used (prompt, base files with selectable path
  and preview via `/api/jobs/<id>/inputs/<field>`, referenced jobs
  with preview), other parameters, advanced/command, and actions
  (download, restore to form, cancel, "Send to…").

## Checklist for a new tool or capability

E.g. a new video tool, or a client-side capability like Animation:

1. **`src/lib/tools.json`**: register the tool (id, command, fields with
   `group`, `required`, `accept`, `ui.icon`, `ui.tagline`). Don't version
   weights; input fields with the correct `accept`.
2. **`tools/<Tool>Tool.tsx`**: component with only the **configuration content**
   (no GenerateBar, no result) + registration in `tools/index.ts`
   (`TOOL_COMPONENTS`).
3. **Types/ToolRail**: include the tool in `types` (Audio/Image/3D/Animation group) and in
   `categories` (color metadata); define an exclusive `ui.icon` in
   `ToolRail.tsx` (`ICONS`). Fill `ui.tagline` (up to 2 lines),
   `ui.source` and a short `label` in `tools.json`.
4. **Viewport/Canvas**: the viewer is chosen by the artifact type
   (`image`/`audio`/`model`/`file`), not by tool ID; use
   `CanvasWorkbench`/`ArtifactGallery` and only add extras via metadata or
   `getCompareCandidate`. Define `Artifact.role` for new outputs. Validate
   clicking each card (dock, Assets/History) and the A/B comparison when there is
   a compatible input.
5. **Loading**: choose the `LoadingPresetId` in `LoadingStage.tsx` (or `file`
   fallback) and define the real inputs that feed the skeleton. Validate `queued`,
   `running`, reduced motion, fallback without input and transition to the result.
6. **Chains**: if the output can feed another tool, add it to
   `useArtifactActions` (row of the table above); if it accepts inputs, include
   `CanvasSourceButton` in the form and ensure the field's `accept`
   works with drag & drop.
7. **Mock**: update `src/ui/mock_tool.py` to generate a test artifact of the
   new type (keeps dev viable without runtimes).
8. **Validate**: `tsc --noEmit`, real generation in the dev container, round-trip
   chain through the UI (see `README.md` → UI development).

## Client-side tools (e.g. Animation)

Tools that run in the browser use `ui.client: true` in `tools.json`:

- **Don't** create a container job for them (`server.py` rejects `POST
  /api/jobs` for client-side tools).
- The final file is sent via `POST /api/artifacts?tool=<id>` (header
  `X-Filename`, binary body, optional `X-Meta` in JSON) and enters
  history/assets as a `done` job (`JobManager.import_artifact`).
- In `ConfigPanel`, the fixed footer uses the tool's action component
  (`AnimationActionBar`) instead of `GenerateBar`.
- The editing state lives in the client-side engine (`src/ui/web/src/animation/`),
  shared between panel and viewport via `useSyncExternalStore`.
- Activating a `ui.client` tool clears `selectedJobId`/`selectedAssetKey` so the
  workspace appears; clicking an asset with it active shows the asset in the
  viewport and offers "Back to …" (besides clicking the rail again).
- Auxiliary presets (e.g. bone mapping) can be persisted in the
  workspace at `.aigametools/presets/<type>` via dedicated endpoints
  (`/api/presets/bonemap`).
- **3D viewport preferences** (`auto_rotate`, `skeleton`, `grid`,
  `lighting`, `shading`, `projection` and legacy `wireframe`) live in the user state
  (`ui-state.json`, `viewer` section) and apply to all previews. The buttons only
  appear when the capability exists (bones only when the GLB has a skeleton;
  shape with attached bones also shows).
- Steps 2–5 and 7 of the checklist still apply; step 6 (mock) doesn't
  apply (there is no runtime/process).

### Animation tab: two sources

- **Rigged model** is always visible, **above the tabs** (outside them).
- **`Upload` and `Catalog` tabs**: `Upload` loads an animated file for immediate
  use (doesn't persist to the catalog); `Catalog` applies ready-made clips to the
  already loaded model (if missing, shows a passive warning).
- Static catalog served from `public/animation-catalog/` (CC0 GLBs,
  `catalog.json`, SVG thumbnails). Cards are grouped in **accordions by
  rig** (`Collapsible`, open by default) and displayed in a **grid**
  (`.asset-card`/`.asset-thumb`). Search by name/tag/rig + loop/root
  motion chips (`src/animation/catalog.ts`); no tag/rig filter for now.
- No internal scroll: `.config-scroll` scrolls the groups and cards.
- Source state in the engine: `sourceKind: "upload" | "catalog"`, `sourceRig`,
  `catalogKey`. The cleanup effect only resets the **upload** source; switching to the
  catalog doesn't erase the selection unexpectedly.
- **Mapping/target**: SkinTokens humanoid outputs are canonicalized to
  Mesh2Motion-style bone names (`pelvis`, `spine_01`, `upperarm_l`,
  `lowerarm_l`, `thigh_l`, `calf_l`, `ball_l`, fingers) before export; original
  names stay in node extras. The animation engine resolves GNM, Mixamo, SOMA/ARDY
  and canonical names with hierarchy-aware chains (spine/neck/fingers) and
  fills missing bones by **auto-map by position/hierarchy**
  (`mapBonesByPosition`), reporting `mappingSource: "hybrid"` when both are used;
  **Position** forces geometry and **Names** uses aliases only. The panel shows
  counts/labels and the eye button highlights the target bone in the viewport
  (`highlightTargetBone`).
- **Compatibility**: the target is classified (`humanoid`/`quadruped`/`bird`/
  `other`). The catalog recommends compatible groups and shows a **warning**
  when no group fits (`src/animation/kinds.ts`). If there are no tracks,
  the footer disables export with a hint.
- `server.py` serves static `.glb`/`.gltf`/`.bin` with their own MIME; the
  catalog is generated by `build/vendor-mesh2motion-animations.py` (pinned commit).

## Tool readiness and settings modal

- Dependency status lives in `WorkspaceProvider` (adaptive polling of
  `/api/dependencies`: ~1s with active download, ~3s idle, 10s with the tab
  hidden), shared by `ToolRail`, chain actions and `SettingsModal`. A
  package is ready when `status` is `installed` or `embedded`; each `ui_tools`
  of the package inherits this state.
- `ToolRail` lists directly the ready tools (`isToolReady`) of
  `activeType`; the top switch disables types with no ready tool. If the active
  tool becomes unavailable, it selects the first ready one of the type (or
  global); if none is ready, `toolId` is null and `ConfigPanel` shows guidance to
  open Settings → Tools.
- `useArtifactActions` also filters chain actions ("Send to…",
  "Image to 3D Shape", "Texture", etc.) whose `targetToolId` is not ready.
- `localai`/`qwen3` (prompts and naming) have no `ui_tools` and don't block any
  tool or the extensions button.
- `settingsOpen`/`settingsTab` live in `WorkspaceProvider`: the Topbar gear
  opens on **General**; the rail **Extensions** button opens on
  **Tools**. `SettingsModal` is rendered by `StudioLayout` and uses the
  same workspace dependency state.

## Settings (modal) and external dependencies

The Topbar gear opens `SettingsModal` (modal, never popover):

- Overlay with `role="dialog"`, `aria-modal`, focus on close, `Esc` and
  backdrop click; body with scroll, fixed header/tabs.
- **General**, **AI prompts** and **Tools** tabs (Tools is split by tool category).
- **General** reads `/api/health` and `/api/ui-state`: mode, version, endpoint,
  workspace, uploads, outputs, data dir, runtimes dir, disk, GPU (vendor/architecture),
  architecture and the `naming.auto` toggle (automatically name jobs/assets with
  the local Qwen3-4B model; default on). The prompts used by that model are edited
  in **AI prompts** (see below).
- **Tools** reads `/api/dependencies` and shows **one card per UI tool** (`tools.json`),
  plus a "Prompt improvement and translation" card for `localai`/`qwen3`:
  every requirement of the tool is listed as a download row (runtime and
  weights separately), including **shared** dependencies (e.g. Qwen3 appears in
  the FLUX, TRELLIS and prompt cards), with size, status, progress and log.
- **Downloads are parallel** and continue with the modal closed; they also appear
  in the topbar queue popover (see "Queue and history"), which owns
  Pause/Resume/Cancel. A card row shows the same controls for its operation.
- Actions per requirement row: download/reinstall, pause/resume/cancel, and,
  when installed, a green **Installed** chip with a trash button (embedded
  packages show "Bundled" and cannot be removed).
- Removing a shared package is blocked while a dependent is installed or
  downloading: the server returns the reason and the card shows it inline
  (e.g. remove FLUX and TRELLIS before Qwen3).
- External token (TRELLIS.2/DINOv3) is requested **on the row** when starting the
  download, in a `password` field; it is not persisted.
- Actions only disappear when the package is really embedded (`embedded`), as
  in the old offline AppImage; the AppImage shell and the container are
  `installable`.
- Status is lightweight polling (`/api/dependencies`, with `since` for logs) and
  the backend keeps a persistent operation list (`setup/state.json`); jobs don't
  install runtimes silently (`AIGAMETOOLS_FETCH_ON_JOB=0`).
- New recipes: add an entry to the manifest, a script in
  `src/cli/recipes/`, small assets to the manifest and test status/installation
  without committing weights.
- The **`localai`** package (Local AI runtime) appears in the prompt card: in the
  container it allows downloading/removing the runtime (`llama.cpp` CPU); in the
  AppImage it appears as "Included". The **`qwen3`** shared text model
  (`Qwen3-4B-Q8_0.gguf`) is used by FLUX, TRELLIS and prompt/naming and is listed
  in every card that requires it. With `naming.auto=true`, the deterministic
  programmatic composer always derives a faithful title (same language as the
  input) and a separate snake_case file stem from the tool fields/context; the
  local model only refines job/base titles when available, and invalid or
  unrelated replies fall back to the programmatic title. Without the model,
  naming still works through the programmatic composer. With
  `naming.auto=false`, the server keeps the legacy prompt-derived title and
  files `<tool>-<jobid>.<ext>` without trying to download anything.

### AI prompts (Settings → AI prompts)

- `PromptsSettings.tsx` customizes the instructions given to the local Qwen3-4B
  for job/asset naming, translation and inline improvement. Overrides live in
  `ui-state.json` under `prompts` (`naming.job`, `naming.asset`, `translate`
  and `improve` keyed by `tool_id:field` or `default`); an empty string removes
  the override and restores the built-in prompt.
- The naming templates (`src/lib/naming.py`) are rendered with placeholders:
  `{tool_id}`, `{tool_label}`, `{tool_description}`, `{tool_family}`,
  `{inputs}`, `{params}`, `{outputs}`, `{examples}`, `{candidate_title}`; asset
  prompts also receive `{job_name}`, `{base_name}`, `{base_title}`,
  `{base_instruction}`, `{base_rule}`, `{asset_kind}`, `{asset_role}`,
  `{asset_ext}`, `{asset_index}`, `{asset_total}` and `{asset_primary}`.
  Unknown placeholders become empty. Default templates ask for natural titles
  (not snake_case) in the input language and pass the programmatic suggested
  title as an anchor.
- Inputs are summarized for the model from structured tool metadata (`naming`
  hints such as `primary`/`modifiers` fields), the tool description, text
  fields, selects/checkboxes, meaningful numeric parameters (quality knobs such
  as steps/cfg are omitted) and referenced jobs resolved to their title/prompt
  (never the raw UUID). Unknown/legacy tool ids still derive context from the
  raw values.
- The first named asset defines the base title and base file stem; later assets
  reuse them and receive deterministic natural suffixes in the title (LOD index,
  normal map, texture, format) and snake_case suffixes in the filename. Only
  the job and base asset call the model to refine their titles; sibling outputs
  are named programmatically.
- Programmatic titles are preferred over model output unless it normalizes to a
  readable title and shares meaningful content tokens with the job context;
  random strings, snake_case identifiers, extensions and unrelated subjects are
  rejected. The filename stem is always derived separately with `slugify`
  (ASCII snake_case), so displaying `Golden Trumpet Tree` publishes
  `golden_trumpet_tree.glb`.
- `GET /api/prompts/defaults` returns the built-in templates, their supported
  placeholders and every improvement guide; saving reuses `POST /api/ui-state`.
  The server validates types, a 4000-character limit and guide keys before
  persisting.

## Default prompt editor and Local AI

- All `textarea` fields of the forms use `PromptTextarea`
  (`src/ui/web/src/components/PromptTextarea.tsx`), which centralizes auto-resize,
  character counter, restore state and the two AI buttons in the bottom-right
  corner: **T** (translate to English, tooltip "Translate to English")
  and **Improve** (wand icon, translates before improving).
- The buttons are disabled with empty text, during the request, when
  restoring a job and when `localaiReady` is false; in the latter case the tooltip
  guides installing the runtime and Qwen3-4B in Settings → Tools. While the action runs,
  the textarea is locked and the response of old requests is discarded.
- `POST /api/prompts/translate` translates via `llama-completion` from the `localai`
  runtime using the shared `qwen3` model and the translation system prompt
  (customizable in Settings → AI prompts); `POST /api/prompts/improve` always translates first and then:
  - in `audio.music` (`prompt`/`lyrics`), prefers the native command
    `acestepmusic format-input` (the tool's LM format_sample, without loading
    DiT or generating audio) when the runtime exposes it;
  - in the other tools/fields, uses the local model with specific `PROMPT_GUIDES`
    (FLUX.2 Klein 4B, MOSS SoundEffect v2, Piper TTS, ACE-Step), each overridable
    in Settings → AI prompts.
- The `negative` field is refined as negative terms, not as a positive
  description; the context includes `tool_id` and `field`, and the backend validates that the
  field exists and is a `textarea`. Failures return an error in a toast; the result
  replaces the field content directly.
- For the native provider, the `acestepmusic` wrapper exposes
  `format-input --prompt/--lyrics [--json]`; `cli_format.py` loads only the
  `LLMHandler`/`format_sample`. Older runtimes without the command keep using
  the local fallback automatically.

## Onboarding modal

`OnboardingModal` (`src/ui/web/src/components/OnboardingModal.tsx`) is the
first-run wizard rendered by `StudioLayout`; it replaces the old language-only
dialog and is gated by `onboardingOpen` from the store.

- Four slides: **Welcome** (pitch + interface language), **Hardware**
  (machine summary and compatibility), **Tools** (every tool with inline
  downloads) and **Ready** (summary).
- Completion lives in the server `ui-state.json` (`onboarding.done` +
  `onboarding.version`); `ONBOARDING_VERSION` in the store lets a future UI
  change show it again. `Skip`, `Esc` and the close button also mark it done;
  Settings → General has **Show onboarding again** (`replayOnboarding`).
- Language is chosen on the first slide (`setLocale`, same persistence as
  before); Settings → General keeps the language selector.
- Hardware requirements come from each dependency's `hardware` block in
  `src/installer/dependencies.json` (`compute: cpu|gpu|any|none`, `backends`,
  `min_vram_gb`, `min_ram_gb`, `note`), exposed by `/api/dependencies`. The
  verdict combines it with `/api/health` (GPU vendor/architecture, disk) and
  `/api/system` (CPU, RAM, GPU name, VRAM) in
  `components/onboarding/hardware.ts`: `ready`, `limited`, `unavailable`, `cpu`
  or `browser`.
- Tool cards invert `ui_tools` with `buildRequirementSources`
  (`utils/dependencies.ts`, shared with Settings) and install the missing
  runtime/model parts of the tool plus its shared requirements through
  `installDependency`; progress, pause/resume/cancel reuse the workspace
  dependency state, and downloads continue in the background after the modal
  closes. TRELLIS.2 asks for its external token inline (never persisted).
- Accessibility: `role="dialog"`, `aria-modal`, focus trap, `Esc` to skip,
  focus restore, body scroll lock, `aria-live` progress and reduced-motion
  support.

## Execution environments

- **Dev**: `./build-container.sh --dev` — real backend on :7861 (runtimes and
  weights downloaded by the UI into the `/data/state` volume, RDNA3 GPU), Vite frontend with
  HMR on :7860. No mock (`AIGAMETOOLS_UI_MOCK=0`).
- **Compiled/AppImage**: `dist` generated with `npm run build` (inside the
  dev container it writes to the host) — served by `server.py`. The AppImage is a
  shell: it uses the host Python when compatible or downloads a portable one, and the
  dependencies go to `~/.local/share/aigametools`.
