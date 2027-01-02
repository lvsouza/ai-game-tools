export type FieldType =
  | "textarea"
  | "text"
  | "number"
  | "integer"
  | "select"
  | "checkbox"
  | "file"
  | "job";

export interface ToolField {
  name: string;
  label: string;
  type: FieldType;
  arg?: string;
  required?: boolean;
  placeholder?: string;
  default?: unknown;
  min?: number;
  max?: number;
  step?: number;
  options?: string[];
  accept?: string;
  /** Capabilities inspected from file content that this field requires. */
  requires_capabilities?: string[];
  help?: string;
  positional?: boolean;
  false_arg?: string;
  omit_true?: boolean;
  /** Prefix applied to the value (e.g. "resolution=" for --opt). */
  value_prefix?: string;
  /** Automatically removes the background when receiving an image. */
  remove_bg?: boolean;
  /** Hidden fields marked when the image already went through background removal. */
  preprocess_flags?: string[];
  /** Masks can be painted over the image in this field using the mask editor. */
  mask_source_field?: string;
  /** Allows multiple uploaded files in this field (values are submitted as a list). */
  multiple?: boolean;
  /** Maximum number of files for a multiple field. */
  max_files?: number;
  /** Image fields can be cropped/rotated/flipped/resized in the frame editor. */
  image_frame?: boolean;
  /** Image fields can be expanded (outpainted), writing the generated mask to this field. */
  expand_mask_field?: string;
  /** Form fields synchronised with the final image dimensions after frame/expand edits. */
  sync_size_fields?: string[];
  /** UI-only metadata: which section renders the field. */
  group?: "primary" | "advanced";
  /** Autocomplete suggestions for text/number inputs. */
  datalist?: string[];
  /** Accessible technical explanation (info icon + tooltip). */
  tooltip?: string;
  /** Friendly labels for select options (the submitted value stays the original). */
  optionLabels?: Record<string, string>;
  /** Internal compatibility field: never rendered in the generic form. */
  hidden?: boolean;
}

export interface ToolUI {
  icon?: string;
  tagline?: string;
  /** Short link to the upstream repository/model shown in the header. */
  source?: { label: string; url: string };
  /** Tool executed in the browser; does not create a container job. */
  client?: boolean;
  /** Not shown in the ToolRail (entry only through another artifact's actions). */
  hidden?: boolean;
  /** Label of the "Generate again" button when re-running a selected asset. */
  generateAgain?: string;
  /** Quality may vary; the UI shows an Experimental badge. */
  experimental?: boolean;
}

export interface ToolPipelineStep {
  command?: string[];
  fields?: string[];
  job_arg?: string;
  when?: { field: string; equals?: unknown };
  when_in?: { field: string; values?: unknown[] };
  when_file?: string;
  when_false?: string;
  output?: {
    arg?: string;
    ext?: string;
    positional?: boolean;
    none?: boolean;
  };
}

export interface ToolConfig {
  id: string;
  label: string;
  category: string;
  description: string;
  stage?: string;
  command: string[];
  job_arg?: string;
  keep_job_dir?: boolean;
  pipeline?: ToolPipelineStep[];
  output: {
    arg?: string;
    ext: string;
    ext_field?: string;
    positional?: boolean;
    none?: boolean;
    glob?: string;
    globs?: string[];
  };
  artifacts: { type: string; glob: string }[];
  fields: ToolField[];
  ui?: ToolUI;
}

export interface ToolCategory {
  id: string;
  label: string;
  tools: string[];
}

export interface WorkspaceType {
  id: string;
  label: string;
  icon?: string;
  tools: string[];
}

export type ViewerLighting = "studio" | "neutral" | "contrast";
export type ViewerShading = "textured" | "clay" | "wireframe";
export type ViewerProjection = "perspective" | "orthographic";

export interface ViewerPrefs {
  auto_rotate: boolean;
  wireframe: boolean;
  skeleton: boolean;
  grid: boolean;
  lighting: ViewerLighting;
  shading: ViewerShading;
  projection: ViewerProjection;
}

export interface PromptOverrides {
  naming: { job: string; asset: string };
  translate: string;
  improve: Record<string, string>;
}

export interface UiState {
  sidebars: { config: boolean; assets: boolean };
  random_seed: Record<string, boolean>;
  viewer: ViewerPrefs;
  favorites: Record<string, boolean>;
  naming: { auto: boolean };
  prompts: PromptOverrides;
  language: "en" | "pt-BR" | null;
  onboarding: { done: boolean; version: number };
}

export interface PromptDefaults {
  naming: {
    job: string;
    asset: string;
    variables: { job: string[]; asset: string[] };
  };
  translate: string;
  improve: Record<string, string>;
}

export interface VegetationCatalogItem {
  id?: number;
  name: string;
  botanicalName?: string;
  kind?: string;
  type?: string;
  variants?: string[];
  height?: number;
  shape?: string;
  barkType?: string;
  alias?: string;
  tags?: string[];
  regions?: string[];
  habitats?: string[];
  traits?: string[];
}

export interface VegetationCatalogResponse {
  items: VegetationCatalogItem[];
  count: number;
  kinds?: string[];
  scope?: string;
}

export interface VegetationSchema {
  version?: number;
  species?: string | null;
  kind?: string;
  preset?: Record<string, unknown>;
  limits?: Record<string, [number, number]>;
  limitsByKind?: Record<string, Record<string, [number, number]>>;
  limitsBySpecies?: Record<string, [number, number]>;
  options?: Record<string, unknown[]>;
  kinds?: string[];
  assetVariants?: Record<string, string[]>;
  variantChoices?: string[];
  capabilities?: Record<string, string[]>;
  ground?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface CharacterOption {
  id: string;
  label: string;
  color?: string;
}

export interface CharacterPreset {
  id: string;
  label: string;
  description?: string;
  recipe?: Record<string, unknown>;
}

export interface CharacterVariantInfo {
  label?: string;
  vertices?: number;
  triangles?: number;
  identity_dim?: number;
  expression_dim?: number;
  joints?: number;
  deformation_joints?: number;
  identity_groups?: Record<string, string[]>;
  identity_names?: string[];
  expression_names?: string[];
  expression_groups?: Record<string, string[]>;
  joint_names?: string[];
  joint_parents?: number[];
  deformation_joint_names?: string[];
  [key: string]: unknown;
}

export interface CharacterCatalog {
  kind?: string;
  version?: number;
  gnm_version?: string;
  variants?: Record<string, CharacterVariantInfo>;
  expressions?: CharacterOption[];
  gender?: CharacterOption[];
  ethnicity?: CharacterOption[];
  exports?: string[];
  atlas?: Record<string, unknown>;
  presets?: CharacterPreset[];
  skin_tones?: CharacterOption[];
  eye_colors?: CharacterOption[];
  defaults?: Record<string, unknown>;
  installed?: boolean;
  [key: string]: unknown;
}

export interface ToolsConfig {
  version: string;
  default_port: number;
  categories: ToolCategory[];
  types: WorkspaceType[];
  tools: Record<string, ToolConfig>;
  workspace?: string;
  uploads_dir?: string;
  outputs_dir?: string;
}

export type DependencyPartStatus =
  | "missing"
  | "partial"
  | "installed"
  | "embedded"
  | "not-required";

export type DependencyStatus = DependencyPartStatus | "removed";

export interface DependencyPart {
  required: boolean;
  label?: string;
  target?: string;
  size?: number;
  status: DependencyPartStatus;
  missing?: string[];
  recipes?: string;
  installed?: boolean;
  installed_size?: number;
}

export interface DependencyHardware {
  /** Where the tool runs: cpu, gpu, either (any) or none (plain data). */
  compute?: "cpu" | "gpu" | "any" | "none";
  /** GPU APIs the tool can use: rocm, cuda, vulkan. */
  backends?: string[];
  /** Recommended minimum VRAM in GB for GPU tools. */
  min_vram_gb?: number;
  /** Recommended minimum system RAM in GB. */
  min_ram_gb?: number;
  note?: string;
}

export interface DependencyTool {
  id: string;
  label: string;
  description: string;
  icon: string;
  category: string;
  ui_tools: string[];
  model: { name?: string; repo?: string; license?: string };
  hardware?: DependencyHardware;
  requires?: string[];
  requires_token: boolean;
  token_parts: string[];
  token_hint?: string;
  token_url?: string;
  mode?: string;
  embedded?: boolean;
  status: DependencyStatus;
  installed_size: number;
  total_size: number;
  parts: { runtime?: DependencyPart; models?: DependencyPart };
}

export interface DependencyOperation {
  id: string;
  kind: "install" | "remove" | string;
  tool: string;
  parts: string[];
  status:
    | "queued"
    | "running"
    | "paused"
    | "done"
    | "error"
    | "canceled"
    | "interrupted";
  progress: number;
  bytes_done?: number;
  bytes_total?: number;
  speed?: number;
  eta?: number | null;
  step: string;
  file?: string | null;
  file_done?: number;
  file_total?: number;
  logs: string[];
  log_seq?: number;
  error: string | null;
  created?: string;
  started: string;
  finished: string | null;
  cancel_requested?: boolean;
  paused?: boolean;
  log_path?: string;
  depends_on?: string[];
  pid?: number;
}

export interface DependenciesStatus {
  ok: boolean;
  mode: "container" | "appimage" | string;
  embedded?: boolean;
  installable?: boolean;
  data_dir: string;
  runtimes_dir: string;
  tools: DependencyTool[];
  /** First active operation (compatibility). */
  active: DependencyOperation | null;
  /** All active operations: downloads run in parallel. */
  operations?: DependencyOperation[];
  queue?: DependencyOperation[];
  history?: DependencyOperation[];
  canceled?: boolean;
}

export interface HealthInfo {
  ok: boolean;
  time: string;
  mode?: string;
  embedded?: boolean;
  installable?: boolean;
  version?: string;
  commit?: string;
  tools_version?: string;
  workspace?: string;
  uploads_dir?: string;
  outputs_dir?: string;
  data_dir?: string;
  runtimes_dir?: string;
  tools_count?: number;
  dependencies?: {
    total: number;
    installed: number;
    missing: number;
    active: number;
    queued?: number;
  };
  disk?: { total: number; used: number; free: number } | null;
  device?: {
    gpu: boolean;
    vendor?: string;
    arch?: string;
    kfd: boolean;
    dri: boolean;
    nvidia?: boolean;
    gpu_arch: string;
  };
}

export interface UpdateAsset {
  name: string;
  url: string;
  size: number | null;
}

export interface UpdateInfo {
  current: string;
  latest: string | null;
  latest_tag: string | null;
  update_available: boolean;
  release_name: string | null;
  release_url: string;
  releases_url: string;
  repo_url: string;
  published_at: string | null;
  prerelease: boolean;
  release_notes: string | null;
  assets: UpdateAsset[];
  checked_at: number | null;
  source: "github" | "cache" | "unavailable" | "disabled";
}

export interface SystemMetrics {
  time?: string;
  cpu?: { usage: number | null; cores?: number; name?: string; temperature?: number | null };
  ram?: { used: number; total: number; percent: number } | null;
  gpu?: {
    available: boolean;
    vendor?: string;
    name?: string;
    usage?: number | null;
    vram_used?: number | null;
    vram_total?: number | null;
    temperature?: number | null;
  };
}

export type ArtifactType = "audio" | "image" | "model" | "file";

export interface Artifact {
  name: string;
  /** Friendly name generated by the local AI (fallback: job name in the UI). */
  title?: string | null;
  title_source?: string | null;
  type: ArtifactType;
  size: number;
  mime: string;
  url: string;
  path?: string | null;
  primary?: boolean;
  /** Internal file (reports/metadata): hidden from the Assets library. */
  internal?: boolean;
  /** Semantic role of the artifact in the preview (model, preview, texture, normal-map...). */
  role?: string | null;
  /** ARDY editor variation sequence that produced this artifact. */
  variation?: number | string | null;
  /** ARDY editor animation id/order for per-tab preview artifacts. */
  animation_id?: string | null;
  animation_index?: number | null;
  animation_name?: string | null;
  /** Content capabilities inspected by the backend. */
  capabilities?: string[];
}

export type JobStatus = "queued" | "running" | "done" | "error" | "canceled" | "interrupted";

/** Progress of a running job, parsed by the server from the engine output. */
export interface JobProgress {
  percent?: number | null;
  indeterminate?: boolean;
  phase?: string | null;
  phase_index?: number;
  phase_total?: number;
  step?: number | null;
  steps?: number | null;
  rate?: string | null;
  /** Seconds remaining (engine ETA when available, otherwise an estimate). */
  eta?: number | null;
  eta_source?: "engine" | "estimate" | string | null;
  updated?: string | null;
}

/** Live intermediate image published while a job is still generating. */
export interface JobPreview {
  url: string;
  version: string;
  updated?: number | null;
}

export interface JobSummary {
  id: string;
  tool: string;
  label: string;
  title?: string;
  title_source?: string | null;
  stage?: string;
  pipeline_id?: string | null;
  parent_job_id?: string | null;
  thumbnail_url?: string | null;
  status: JobStatus;
  created: string | null;
  updated: string | null;
  started?: string | null;
  queue_position: number;
  progress?: JobProgress | null;
  artifacts: Artifact[];
  error: string | null;
  values?: Record<string, unknown>;
  workspace?: string | null;
  outputs_dir?: string | null;
  variation_count?: number;
  ardy_editor?: boolean;
}

export interface LogEntry {
  n: number;
  stream: "stdout" | "stderr";
  text: string;
  /** Engine progress line (tqdm/sd-cli/marker); hidden from the log panel. */
  progress?: boolean;
}

export interface JobSnapshot extends JobSummary {
  started: string | null;
  finished: string | null;
  returncode: number | null;
  values: Record<string, unknown>;
  advanced: string;
  command: string[];
  output: string | null;
  job_dir: string | null;
  preview?: JobPreview | null;
  log: LogEntry[];
  log_version: number;
}

export interface AssetAnalysis {
  valid: boolean;
  kind: string;
  format: string;
  capabilities: string[];
  error?: string | null;
  details?: Record<string, unknown>;
}

export interface UploadResult {
  path: string;
  name: string;
  size: number;
  analysis?: AssetAnalysis;
}

export interface FileMeta {
  path: string;
  name: string;
  size: number;
  blobUrl?: string;
  thumbnailUrl?: string;
  analysis?: AssetAnalysis;
}

export const TERMINAL_STATUSES: JobStatus[] = ["done", "error", "canceled", "interrupted"];

export function isTerminal(status: JobStatus | string): boolean {
  return TERMINAL_STATUSES.includes(status as JobStatus);
}
