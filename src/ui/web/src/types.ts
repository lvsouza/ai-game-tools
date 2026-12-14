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
  /** Ferramenta executada no navegador; não gera job de CLI. */
  client?: boolean;
  /** Não aparece no ToolRail (entrada só por ações de outro artifact). */
  hidden?: boolean;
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

export interface ViewerPrefs {
  auto_rotate: boolean;
  wireframe: boolean;
  skeleton: boolean;
}

export interface UiState {
  sidebars: { config: boolean; assets: boolean };
  random_seed: Record<string, boolean>;
  viewer: ViewerPrefs;
}

export interface ToolsConfig {
  version: string;
  default_port: number;
  categories: ToolCategory[];
  tools: Record<string, ToolConfig>;
  workspace?: string;
  uploads_dir?: string;
  outputs_dir?: string;
}

export type ArtifactType = "audio" | "image" | "model" | "file";

export interface Artifact {
  name: string;
  type: ArtifactType;
  size: number;
  mime: string;
  url: string;
  primary?: boolean;
}

export type JobStatus = "queued" | "running" | "done" | "error" | "canceled" | "interrupted";

export interface JobSummary {
  id: string;
  tool: string;
  label: string;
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
