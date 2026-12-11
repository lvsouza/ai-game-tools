import { useState, type ReactNode } from "react";
import { FieldRenderer, Chevron } from "./FieldRenderer";
import { useWorkspace } from "../state/store";
import type { ToolConfig, ToolField } from "../types";

interface AdvancedSettingsProps {
  tool: ToolConfig;
}

/** Collapsible section with the advanced parameters + raw CLI args (preserved). */
export function AdvancedSettings({ tool }: AdvancedSettingsProps) {
  const { getValue, setValue, getAdvanced, setAdvanced } = useWorkspace();
  const [open, setOpen] = useState(false);

  const advancedFields: ToolField[] = (tool.fields || []).filter((f) => f.group === "advanced");
  if (advancedFields.length === 0) return null;

  return (
    <div className="adv-settings" data-open={open}>
      <button type="button" className="adv-summary" onClick={() => setOpen(!open)}>
        <Chevron />
        Configurações avançadas
        <span className="muted" style={{ fontWeight: 400 }}>
          · {advancedFields.length} parâmetros
        </span>
      </button>
      {open && (
        <div className="adv-body">
          {advancedFields.map((field) => (
            <FieldRenderer
              key={field.name}
              field={field}
              toolId={tool.id}
              value={getValue(tool.id, field.name)}
              onChange={(value) => setValue(tool.id, field.name, value)}
            />
          ))}
          <div className="field adv-cli">
            <label>Argumentos extras (CLI)</label>
            <textarea
              rows={2}
              spellCheck={false}
              placeholder="--flag extra --outro-valor 10"
              value={getAdvanced(tool.id)}
              onChange={(event) => setAdvanced(tool.id, event.target.value)}
            />
            <p className="hint">
              Texto enviado ao comando depois dos campos do formulário. A saída continua sendo
              gravada no diretório do job.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

interface CollapsibleProps {
  title: string;
  badge?: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
}

/** Generic expandable panel used by tool screens (log, details…). */
export function Collapsible({ title, badge, children, defaultOpen = false }: CollapsibleProps) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="adv-settings" data-open={open}>
      <button type="button" className="adv-summary" onClick={() => setOpen(!open)}>
        <Chevron />
        {title}
        {badge}
      </button>
      {open && <div className="adv-body">{children}</div>}
    </div>
  );
}
