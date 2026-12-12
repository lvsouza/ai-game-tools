export type FieldType =
  | "textarea"
  | "text"
  | "number"
  | "integer"
  | "select"
  | "checkbox"
  | "file";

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
}

export interface ToolConfig {
  id: string;
  label: string;
  category: string;
  description: string;
  command: string[];
  output: { arg?: string; ext: string; ext_field?: string; positional?: boolean };
  artifacts: { type: string; glob: string }[];
  fields: ToolField[];
  ui?: ToolUI;
}

export interface ToolCategory {
  id: string;
  label: string;
  tools: string[];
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
}

export const TERMINAL_STATUSES: JobStatus[] = ["done", "error", "canceled", "interrupted"];

export function isTerminal(status: JobStatus | string): boolean {
  return TERMINAL_STATUSES.includes(status as JobStatus);
}
