import { useState } from "react";
import { IconSparkles, IconLoader, IconRefresh } from "./icons";
import { useWorkspace, useTool } from "../state/store";
import { useSubmitJob } from "../hooks/useSubmitJob";

interface GenerateBarProps {
  toolId: string;
  busy?: boolean;
}

/** Prominent generation button + contextual clear; cancelamento fica na fila da topbar. */
export function GenerateBar({ toolId }: GenerateBarProps) {
  const tool = useTool(toolId);
  const { formLocked, formRestoring, clearToolForm } = useWorkspace();
  const submit = useSubmitJob(tool);
  const [sending, setSending] = useState(false);

  if (!tool) return null;

  const locked = formLocked || formRestoring;

  const handleClick = async () => {
    if (locked || sending) return;
    setSending(true);
    try {
      await submit();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="generate-bar">
      <button
        type="button"
        className="btn primary generate-btn"
        onClick={handleClick}
        disabled={sending || locked}
        title={locked ? "Campos vinculados a uma geração; clique em Limpar para editar" : "Gerar"}
      >
        {sending ? (
          <>
            <IconLoader size={17} className="spinner" /> Enviando…
          </>
        ) : (
          <>
            <IconSparkles size={17} /> Gerar
          </>
        )}
      </button>
      <button
        type="button"
        className="btn subtle generate-clear"
        onClick={() => clearToolForm(tool.id)}
        disabled={sending || formRestoring}
        title="Limpar campos do formulário"
      >
        <IconRefresh size={15} /> Limpar
      </button>
    </div>
  );
}
