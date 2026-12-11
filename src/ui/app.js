"use strict";

const state = {
  config: null,
  tools: {},
  toolId: null,
  jobId: null,
  logSince: 0,
  pollTimer: null,
  fileValues: {},
  submitting: false,
};

const els = {};

function $(id) {
  return document.getElementById(id);
}

function toast(message, kind = "") {
  const node = els.toast;
  node.textContent = message;
  node.className = `toast ${kind}`.trim();
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => node.classList.add("hidden"), 4200);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text };
  }
  if (!response.ok) {
    throw new Error(data && data.error ? data.error : `HTTP ${response.status}`);
  }
  return data;
}

function categoryLabel(id) {
  const category = (state.config.categories || []).find((item) => item.id === id);
  return category ? category.label : id;
}

function toolLabel(id) {
  const tool = state.tools[id];
  return tool ? tool.label : id;
}

function formatSize(bytes) {
  const value = Number(bytes) || 0;
  if (value >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(2)} GB`;
  if (value >= 1024 ** 2) return `${(value / 1024 ** 2).toFixed(1)} MB`;
  if (value >= 1024) return `${(value / 1024).toFixed(0)} KB`;
  return `${value} B`;
}

function statusLabel(job) {
  switch (job.status) {
    case "queued":
      return job.queue_position > 1 ? `Na fila (#${job.queue_position})` : "Na fila";
    case "running":
      return "Executando";
    case "done":
      return "Concluído";
    case "error":
      return "Erro";
    case "canceled":
      return "Cancelado";
    case "interrupted":
      return "Interrompido";
    default:
      return job.status || "ocioso";
  }
}

function statusClass(status) {
  return ["running", "queued", "done", "error", "canceled", "interrupted"].includes(status)
    ? status
    : "";
}

function renderStoragePaths() {
  if (!els.storagePaths || !state.config) return;
  const parts = [];
  if (state.config.outputs_dir) parts.push(`Saídas: ${state.config.outputs_dir}`);
  if (state.config.uploads_dir) parts.push(`Uploads: ${state.config.uploads_dir}`);
  els.storagePaths.textContent = parts.join("  ·  ");
}

// ------------------------------------------------------------------ sidebar
function renderNav() {
  const nav = els.nav;
  nav.textContent = "";
  for (const category of state.config.categories || []) {
    const heading = document.createElement("div");
    heading.className = "nav-category";
    heading.textContent = category.label;
    nav.appendChild(heading);
    for (const toolId of category.tools) {
      const tool = state.tools[toolId];
      if (!tool) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "nav-tool";
      button.dataset.tool = toolId;
      const strong = document.createElement("span");
      strong.textContent = tool.label;
      const small = document.createElement("small");
      small.textContent = tool.description || "";
      button.append(strong, small);
      button.addEventListener("click", () => selectTool(toolId));
      nav.appendChild(button);
    }
  }
  highlightNav();
}

function highlightNav() {
  for (const button of els.nav.querySelectorAll(".nav-tool")) {
    button.classList.toggle("active", button.dataset.tool === state.toolId);
  }
}

function selectTool(toolId) {
  state.toolId = toolId;
  state.fileValues = {};
  try {
    localStorage.setItem("aigametools.tool", toolId);
  } catch {}
  highlightNav();
  renderTool();
}

// -------------------------------------------------------------------- form
function renderTool() {
  const tool = state.tools[state.toolId];
  if (!tool) return;
  els.title.textContent = tool.label;
  els.description.textContent = tool.description || "";
  els.category.textContent = categoryLabel(tool.category);
  els.advanced.value = "";
  els.formMessage.textContent = "";
  els.fields.textContent = "";

  for (const field of tool.fields || []) {
    els.fields.appendChild(buildField(field));
  }
}

function buildField(field) {
  const wrapper = document.createElement("div");
  wrapper.className = "field";
  if (["textarea", "file"].includes(field.type) || field.help) {
    wrapper.classList.add("wide");
  }

  const label = document.createElement("label");
  label.textContent = field.label || field.name;
  if (field.required) {
    const req = document.createElement("span");
    req.className = "req";
    req.textContent = "*";
    label.appendChild(req);
  }
  wrapper.appendChild(label);

  let input;
  if (field.type === "textarea") {
    input = document.createElement("textarea");
    input.rows = 4;
    if (field.placeholder) input.placeholder = field.placeholder;
    if (field.default !== undefined) input.value = field.default;
  } else if (field.type === "select") {
    input = document.createElement("select");
    const empty = document.createElement("option");
    empty.value = "";
    empty.textContent = "padrão";
    input.appendChild(empty);
    for (const option of field.options || []) {
      const node = document.createElement("option");
      node.value = option;
      node.textContent = option;
      input.appendChild(node);
    }
    if (field.default !== undefined) input.value = field.default;
  } else if (field.type === "checkbox") {
    const check = document.createElement("label");
    check.className = "check";
    input = document.createElement("input");
    input.type = "checkbox";
    input.checked = field.default === true;
    const text = document.createElement("span");
    text.textContent = field.help || "Ativado";
    check.append(input, text);
    wrapper.appendChild(check);
    input.dataset.field = field.name;
    input.dataset.kind = "checkbox";
    if (field.help) {
      // The hint is already shown inside the checkbox label.
    }
    return wrapper;
  } else if (field.type === "file") {
    input = document.createElement("input");
    input.type = "file";
    if (field.accept) input.accept = field.accept;
    const status = document.createElement("div");
    status.className = "file-status";
    status.textContent = "Nenhum arquivo selecionado.";
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      if (!file) {
        delete state.fileValues[field.name];
        status.textContent = "Nenhum arquivo selecionado.";
        status.classList.remove("ok");
        return;
      }
      status.textContent = `Enviando ${file.name} (${formatSize(file.size)})...`;
      status.classList.remove("ok");
      try {
        const response = await fetch("/api/upload", {
          method: "POST",
          headers: { "X-Filename": file.name },
          body: file,
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
        state.fileValues[field.name] = data.path;
        status.textContent = `${data.name} enviado (${formatSize(data.size)})`;
        status.classList.add("ok");
      } catch (error) {
        delete state.fileValues[field.name];
        status.textContent = `Falha no upload: ${error.message}`;
      }
    });
    wrapper.appendChild(input);
    wrapper.appendChild(status);
    input.dataset.field = field.name;
    input.dataset.kind = "file";
    if (field.help) {
      const hint = document.createElement("p");
      hint.className = "hint";
      hint.textContent = field.help;
      wrapper.appendChild(hint);
    }
    return wrapper;
  } else {
    input = document.createElement("input");
    input.type = field.type === "number" || field.type === "integer" ? "number" : "text";
    if (field.type === "integer") input.step = "1";
    if (field.min !== undefined) input.min = field.min;
    if (field.max !== undefined) input.max = field.max;
    if (field.step !== undefined) input.step = field.step;
    if (field.placeholder) input.placeholder = field.placeholder;
    if (field.default !== undefined && field.default !== null) input.value = field.default;
  }

  input.name = field.name;
  input.dataset.field = field.name;
  input.dataset.kind = field.type || "text";
  wrapper.appendChild(input);

  if (field.help) {
    const hint = document.createElement("p");
    hint.className = "hint";
    hint.textContent = field.help;
    wrapper.appendChild(hint);
  }
  return wrapper;
}

function collectValues() {
  const tool = state.tools[state.toolId];
  const values = {};
  for (const field of tool.fields || []) {
    if (field.type === "file") {
      if (state.fileValues[field.name]) values[field.name] = state.fileValues[field.name];
      continue;
    }
    const input = els.fields.querySelector(`[data-field="${CSS.escape(field.name)}"]`);
    if (!input) continue;
    if (field.type === "checkbox") {
      values[field.name] = input.checked;
      continue;
    }
    const raw = input.value;
    if (raw === "" || raw === null) continue;
    if (field.type === "number" || field.type === "integer") {
      const number = Number(raw);
      if (!Number.isNaN(number)) values[field.name] = number;
    } else {
      values[field.name] = raw;
    }
  }
  return values;
}

async function submitJob(event) {
  event.preventDefault();
  if (state.submitting) return;
  const tool = state.tools[state.toolId];
  if (!tool) return;
  state.submitting = true;
  els.generate.disabled = true;
  els.formMessage.textContent = "Enviando...";
  try {
    const payload = {
      tool: state.toolId,
      values: collectValues(),
      advanced: els.advanced.value || "",
    };
    const job = await api("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.jobId = job.id;
    state.logSince = 0;
    els.log.textContent = "";
    els.artifacts.textContent = "";
    renderJob(job);
    startPolling();
    toast("Job enviado para a fila.", "ok");
  } catch (error) {
    els.formMessage.textContent = error.message;
    toast(error.message, "error");
  } finally {
    state.submitting = false;
    els.generate.disabled = false;
  }
}

// --------------------------------------------------------------------- job
function renderJob(job) {
  els.status.textContent = statusLabel(job);
  els.status.className = `status ${statusClass(job.status)}`;
  const pieces = [];
  pieces.push(toolLabel(job.tool));
  if (job.id) pieces.push(job.id);
  if (job.status === "queued" && job.queue_position) pieces.push(`posição ${job.queue_position}`);
  if (job.error) pieces.push(job.error);
  els.meta.textContent = pieces.join(" · ");
  els.queueBadge.textContent =
    job.status === "running"
      ? "1 job executando"
      : job.status === "queued"
        ? `na fila: ${job.queue_position || 1}`
        : "fila vazia";
  els.cancel.disabled = !["queued", "running"].includes(job.status);
  renderArtifacts(job.artifacts || []);
}

function appendLog(entries) {
  if (!entries || entries.length === 0) return;
  const fragment = document.createDocumentFragment();
  for (const entry of entries) {
    const line = document.createElement("span");
    if (entry.stream === "stderr") line.className = "err";
    line.textContent = `${entry.text}\n`;
    fragment.appendChild(line);
  }
  els.log.appendChild(fragment);
  els.log.scrollTop = els.log.scrollHeight;
}

function renderArtifacts(artifacts) {
  els.artifacts.textContent = "";
  for (const artifact of artifacts) {
    const card = document.createElement("div");
    card.className = "artifact";
    const head = document.createElement("div");
    head.className = "artifact-head";
    const name = document.createElement("span");
    name.className = "artifact-name";
    name.textContent = artifact.name;
    const size = document.createElement("span");
    size.className = "artifact-size";
    size.textContent = formatSize(artifact.size);
    head.append(name, size);
    card.appendChild(head);

    if (artifact.type === "audio") {
      const audio = document.createElement("audio");
      audio.controls = true;
      audio.preload = "metadata";
      audio.src = artifact.url;
      card.appendChild(audio);
    } else if (artifact.type === "image") {
      const link = document.createElement("a");
      link.href = artifact.url;
      link.target = "_blank";
      link.rel = "noopener";
      const image = document.createElement("img");
      image.loading = "lazy";
      image.src = artifact.url;
      image.alt = artifact.name;
      link.appendChild(image);
      card.appendChild(link);
    } else {
      const link = document.createElement("a");
      link.className = "button small";
      link.href = `${artifact.url}?download=1`;
      link.textContent = "Baixar";
      card.appendChild(link);
    }
    els.artifacts.appendChild(card);
  }
}

function startPolling() {
  stopPolling();
  state.pollTimer = setInterval(pollCurrent, 800);
  pollCurrent();
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

async function pollCurrent() {
  if (!state.jobId) return;
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(state.jobId)}?since=${state.logSince}`);
    renderJob(job);
    appendLog(job.log || []);
    if (typeof job.log_version === "number") state.logSince = job.log_version;
    if (["done", "error", "canceled", "interrupted"].includes(job.status)) {
      stopPolling();
      refreshHistory();
    }
  } catch (error) {
    stopPolling();
    toast(error.message, "error");
  }
}

async function cancelCurrent() {
  if (!state.jobId) return;
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(state.jobId)}/cancel`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    renderJob(job);
    toast("Cancelamento solicitado.");
  } catch (error) {
    toast(error.message, "error");
  }
}

// ------------------------------------------------------------------ history
async function refreshHistory() {
  if (els.historyPanel.classList.contains("hidden")) return;
  try {
    const data = await api("/api/jobs");
    renderHistory(data.jobs || []);
  } catch (error) {
    toast(error.message, "error");
  }
}

function renderHistory(jobs) {
  els.historyList.textContent = "";
  if (!jobs.length) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.textContent = "Nenhum job ainda.";
    els.historyList.appendChild(empty);
    return;
  }
  for (const job of jobs) {
    const item = document.createElement("div");
    item.className = "history-item";
    const meta = document.createElement("div");
    meta.className = "meta";
    const title = document.createElement("strong");
    title.textContent = `${job.label || job.tool} · ${statusLabel(job)}`;
    const sub = document.createElement("small");
    sub.textContent = `${job.id} · ${job.created || ""}`;
    meta.append(title, sub);
    const right = document.createElement("div");
    right.className = "right";
    const badge = document.createElement("span");
    badge.className = `status ${statusClass(job.status)}`;
    badge.textContent = job.status;
    right.appendChild(badge);
    item.append(meta, right);
    item.addEventListener("click", () => loadJob(job.id));
    els.historyList.appendChild(item);
  }
}

async function loadJob(jobId) {
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(jobId)}?since=0`);
    state.jobId = job.id;
    state.logSince = 0;
    els.log.textContent = "";
    renderJob(job);
    appendLog(job.log || []);
    state.logSince = job.log_version || 0;
    if (["queued", "running"].includes(job.status)) startPolling();
    else stopPolling();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function toggleHistory() {
  els.historyPanel.classList.toggle("hidden");
  if (!els.historyPanel.classList.contains("hidden")) await refreshHistory();
}

// -------------------------------------------------------------------- boot
async function init() {
  els.nav = $("tool-nav");
  els.title = $("tool-title");
  els.description = $("tool-description");
  els.storagePaths = $("storage-paths");
  els.category = $("tool-category");
  els.form = $("tool-form");
  els.fields = $("fields");
  els.advanced = $("advanced");
  els.generate = $("generate");
  els.cancel = $("cancel");
  els.formMessage = $("form-message");
  els.historyPanel = $("history-panel");
  els.historyList = $("history-list");
  els.historyToggle = $("history-toggle");
  els.historyClose = $("history-close");
  els.toast = $("toast");
  els.status = $("job-status");
  els.meta = $("job-meta");
  els.artifacts = $("artifacts");
  els.log = $("log");
  els.queueBadge = $("queue-badge");

  els.form.addEventListener("submit", submitJob);
  els.cancel.addEventListener("click", cancelCurrent);
  els.historyToggle.addEventListener("click", toggleHistory);
  els.historyClose.addEventListener("click", toggleHistory);
  $("log-clear").addEventListener("click", () => {
    els.log.textContent = "";
  });

  try {
    state.config = await api("/api/tools");
    state.tools = state.config.tools || {};
    renderStoragePaths();
    renderNav();
    let initial = null;
    try {
      initial = localStorage.getItem("aigametools.tool");
    } catch {}
    if (!initial || !state.tools[initial]) {
      const firstCategory = (state.config.categories || [])[0];
      initial = firstCategory && firstCategory.tools ? firstCategory.tools[0] : Object.keys(state.tools)[0];
    }
    if (initial) selectTool(initial);
  } catch (error) {
    toast(`Falha ao carregar ferramentas: ${error.message}`, "error");
  }
}

document.addEventListener("DOMContentLoaded", init);
