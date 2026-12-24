import { useCallback, useEffect, useState } from "react";
import { ArrowUpCircle } from "lucide-react";
import { api } from "../api/client";
import { useWorkspace } from "../state/store";
import type { UpdateInfo } from "../types";
import { UpdateModal } from "./UpdateModal";

const UPDATE_POLL_MS = 24 * 60 * 60 * 1000;

export function UpdateIndicator() {
  const { t } = useWorkspace();
  const [info, setInfo] = useState<UpdateInfo | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () => {
      api
        .getUpdate()
        .then((data) => {
          if (alive) setInfo(data);
        })
        .catch(() => undefined);
    };
    void load();
    const timer = window.setInterval(load, UPDATE_POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const close = useCallback(() => setOpen(false), []);

  if (!info?.update_available) return null;
  const latest = info.latest ? `v${info.latest}` : "";

  return (
    <>
      <button
        type="button"
        className={`topbar-btn update-chip${open ? " open" : ""}`}
        onClick={() => setOpen(true)}
        title={t("New version available: {version}", { version: latest })}
        aria-label={t("New version available: {version}", { version: latest })}
      >
        <ArrowUpCircle size={16} />
        <span className="update-chip-label">{t("New version")}</span>
      </button>
      {open && <UpdateModal info={info} onClose={close} />}
    </>
  );
}
