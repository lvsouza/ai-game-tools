import type { ReactNode } from "react";
import { FieldRenderer } from "./FieldRenderer";
import { DisclosureSection } from "./FormControls";
import { useWorkspace } from "../state/store";
import type { ToolConfig, ToolField } from "../types";

interface AdvancedSettingsProps {
  tool: ToolConfig;
}

export function AdvancedSettings({ tool }: AdvancedSettingsProps) {
  const { getValue, setValue, t } = useWorkspace();
  const advancedFields: ToolField[] = (tool.fields || []).filter(
    (f) => f.group === "advanced" && !f.hidden
  );
  if (advancedFields.length === 0) return null;

  return (
    <DisclosureSection title={t("Advanced settings")}>
      {advancedFields.map((field) => (
        <FieldRenderer
          key={field.name}
          field={field}
          toolId={tool.id}
          value={getValue(tool.id, field.name)}
          onChange={(value) => setValue(tool.id, field.name, value)}
        />
      ))}
    </DisclosureSection>
  );
}

interface CollapsibleProps {
  title: string;
  badge?: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
}

export function Collapsible({ title, badge, children, defaultOpen = false }: CollapsibleProps) {
  return (
    <DisclosureSection title={title} badge={badge} defaultOpen={defaultOpen}>
      {children}
    </DisclosureSection>
  );
}
