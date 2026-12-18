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
  help?: string;
  positional?: boolean;
  false_arg?: string;
  omit_true?: boolean;
  /** Prefixo aplicado ao valor (ex.: "resolution=" para --opt). */
  value_prefix?: string;
  /** Remove o fundo automaticamente ao receber uma imagem. */
  remove_bg?: boolean;
  /** Campos ocultos marcados quando a imagem já passou pela remoção de fundo. */
  preprocess_flags?: string[];
  /** UI-only metadata: which section renders the field. */
  group?: "primary" | "advanced";
  /** Sugestões de autocomplete para inputs de texto/número. */
  datalist?: string[];
  /** Explicação técnica acessível (ícone de info + tooltip). */
  tooltip?: string;
  /** Rótulos amigáveis para as opções de um select (o valor enviado é o original). */
  optionLabels?: Record<string, string>;
}

export interface ToolUI {
  icon?: string;
  tagline?: string;
  /** Link curto para o repositório/modelo de origem exibido no header. */
  source?: { label: string; url: string };
  /** Ferramenta executada no navegador; não gera job de CLI. */
  client?: boolean;
  /** Não aparece no ToolRail (entrada só por ações de outro artifact). */
  hidden?: boolean;
  /** Gênero do rótulo "Gerar outro/outra" ao reexecutar um asset selecionado. */
  generateAgain?: "outro" | "outra";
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

export interface UiState {
  sidebars: { config: boolean; assets: boolean };
  random_seed: Record<string, boolean>;
  viewer: ViewerPrefs;
  favorites: Record<string, boolean>;
  naming: { auto: boolean };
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

export interface DependencyTool {
  id: string;
  label: string;
  description: string;
  icon: string;
  category: string;
  ui_tools: string[];
  model: { name?: string; repo?: string; license?: string };
  requires_token: boolean;
  token_parts: string[];
  token_hint?: string;
  token_url?: string;
  allow_mirror?: boolean;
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
}

export interface DependenciesStatus {
  ok: boolean;
  mode: "container" | "appimage" | string;
  embedded?: boolean;
  installable?: boolean;
  data_dir: string;
  runtimes_dir: string;
  tools: DependencyTool[];
  active: DependencyOperation | null;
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

export type ArtifactType = "audio" | "image" | "model" | "file";

export interface Artifact {
  name: string;
  /** Nome amigável gerado pela IA local (fallback: nome do job na UI). */
  title?: string | null;
  title_source?: string | null;
  type: ArtifactType;
  size: number;
  mime: string;
  url: string;
  path?: string | null;
  primary?: boolean;
  /** Arquivo interno (relatórios/metadados): oculto na biblioteca de Assets. */
  internal?: boolean;
  /** Papel semântico do artefato no preview (model, preview, texture, normal-map...). */
  role?: string | null;
}

export type JobStatus = "queued" | "running" | "done" | "error" | "canceled" | "interrupted";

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
  queue_position: number;
  artifacts: Artifact[];
  error: string | null;
  values?: Record<string, unknown>;
  workspace?: string | null;
  outputs_dir?: string | null;
}

export interface LogEntry {
  n: number;
  stream: "stdout" | "stderr";
  text: string;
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
  log: LogEntry[];
  log_version: number;
}

export interface UploadResult {
  path: string;
  name: string;
  size: number;
}

export interface FileMeta {
  path: string;
  name: string;
  size: number;
  blobUrl?: string;
  thumbnailUrl?: string;
}

export const TERMINAL_STATUSES: JobStatus[] = ["done", "error", "canceled", "interrupted"];

export function isTerminal(status: JobStatus | string): boolean {
  return TERMINAL_STATUSES.includes(status as JobStatus);
}
