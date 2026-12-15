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

  const linked = formLocked && !formRestoring;
  const label = linked
    ? `Gerar ${tool.ui?.generateAgain === "outra" ? "outra" : "outro"}`
    : "Gerar";

  const handleClick = async () => {
    if (formRestoring || sending) return;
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
        disabled={sending || formRestoring}
        title={
          formRestoring
            ? "Carregando os parâmetros do asset selecionado…"
            : linked
              ? "Gerar novamente com os mesmos campos do asset selecionado; use Limpar para editar"
              : "Gerar"
        }
      >
        {sending ? (
          <>
            <IconLoader size={17} className="spinner" /> Enviando…
          </>
        ) : (
          <>
            <IconSparkles size={17} /> {label}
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
