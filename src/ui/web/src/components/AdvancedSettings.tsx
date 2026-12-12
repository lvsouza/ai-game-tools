import { useState, type ReactNode } from "react";
import { FieldRenderer, Chevron } from "./FieldRenderer";
import { useWorkspace } from "../state/store";
import type { ToolConfig, ToolField } from "../types";

interface AdvancedSettingsProps {
  tool: ToolConfig;
}

/** Collapsible section with the advanced parameters (all as plain form fields). */
export function AdvancedSettings({ tool }: AdvancedSettingsProps) {
  const { getValue, setValue } = useWorkspace();
  const [open, setOpen] = useState(false);

  const advancedFields: ToolField[] = (tool.fields || []).filter((f) => f.group === "advanced");
  if (advancedFields.length === 0) return null;

  return (
    <div className="adv-settings" data-open={open}>
      <button type="button" className="adv-summary" onClick={() => setOpen(!open)}>
        <Chevron />
        Configurações avançadas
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
