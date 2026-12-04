"use strict";

const $ = (id) => document.getElementById(id);
const POLL_MS = 450;
const MAX_WAIT_MS = 180000;

async function api(path, options = {}) {
  const key = $("apiKey").value.trim();
  const headers = {
    ...(key ? { "X-API-Key": key } : {}),
    ...(options.headers || {}),
  };
  if (!(options.body instanceof FormData)) headers["Content-Type"] = "application/json";

  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    let detail = "";
    try { detail = (await response.json()).detail || ""; } catch (_) { /* non-JSON error */ }
    throw new Error(detail || `HTTP ${response.status}`);
  }
  return response.json();
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function formatAnswer(text) {
  return String(text || "(no answer)")
    .split("\n")
    .map((line) => {
      const safe = escapeHtml(line).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      return safe.startsWith("### ")
        ? `<h4>${safe.slice(4)}</h4>`
        : safe;
    })
    .join("\n");
}

function setStatus(message, kind = "") {
  $("status").textContent = message;
  $("status").className = `status ${kind}`.trim();
}

function setExtractStatus(message, kind = "") {
  $("extractStatus").textContent = message;
  $("extractStatus").className = `extract-status ${kind}`.trim();
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

function updateFileLabel() {
  const file = $("pdf").files[0];
  $("pdfName").textContent = file
    ? `${file.name} (${formatBytes(file.size)})`
    : "No file selected";
  setExtractStatus(file ? `${file.name} selected — ready to extract` : "");
}

function showResult() { $("resultCard").hidden = false; }

function renderTrace(logs) {
  const nodes = logs
    .filter((entry) => entry.event === "orchestrator.node_enter")
    .map((entry) => entry.agent_id)
    .filter(Boolean);
  $("trace").innerHTML = nodes.length
    ? nodes.map((node) => `<span class="node">${escapeHtml(node)}</span>`).join('<span class="arrow">→</span>')
    : '<span class="hint">Waiting for the first agent…</span>';
}

function renderAgents(output) {
  const keys = Object.keys(output).filter((key) => key !== "final_answer");
  $("agents").innerHTML = keys.length
    ? keys.map((key) => {
        const report = output[key] || {};
        const analysis = typeof report === "string" ? report : (report.analysis || JSON.stringify(report, null, 2));
        const risk = report.risk_level ? `<span class="badge">risk: ${escapeHtml(report.risk_level)}</span>` : "";
        return `<details ${key === keys[0] ? "open" : ""}>
          <summary><span>${escapeHtml(key)}</span>${risk}</summary>
          <div class="body">${escapeHtml(analysis)}</div>
        </details>`;
      }).join("")
    : '<p class="hint">No specialist reports were produced.</p>';
}

async function loadHealth() {
  try {
    const health = await api("/health");
    const memory = `${health.memory_backend}: ${health.memory_status}`;
    const bad = memory.includes("unavailable");
    $("health").textContent = `API ${health.status} · ${memory}`;
    $("health").className = `health ${bad ? "bad" : "ok"}`;
  } catch (error) {
    $("health").textContent = `API unreachable: ${error.message}`;
    $("health").className = "health bad";
  }
}

async function submitDocument(query, pdf) {
  if (pdf) {
    setExtractStatus(`Extracting text from ${pdf.name}…`);
    const form = new FormData();
    form.append("file", pdf);
    if (query) form.append("query", query);
    const submitted = await api("/tasks/upload", { method: "POST", body: form });

    const doc = submitted.document || {};
    const chars = doc.char_count != null ? `${doc.char_count} chars` : "text ready";
    setExtractStatus(`Extracted ${chars} from ${pdf.name}`, "ok");
    return submitted;
  }

  return api("/tasks", {
    method: "POST",
    body: JSON.stringify({ input_data: { query } }),
  });
}

async function run() {
  const query = $("query").value.trim();
  const pdf = $("pdf").files[0];
  if (!query && !pdf) {
    setStatus("Enter a question or attach a PDF first.", "error");
    return;
  }

  const button = $("run");
  button.disabled = true;
  setStatus("Submitting…");
  setExtractStatus("");
  showResult();
  $("answer").textContent = "";
  $("errors").textContent = "";
  $("agents").innerHTML = "";
  $("taskId").textContent = "";
  renderTrace([]);

  try {
    const submitted = await submitDocument(query, pdf);
    const taskId = submitted.task_id;
    $("taskId").textContent = `task ${taskId}`;
    setStatus("Running…");

    const deadline = Date.now() + MAX_WAIT_MS;
    let task = submitted;
    while (task.status === "received" || task.status === "processing") {
      if (Date.now() > deadline) throw new Error("Timed out waiting for the workflow");
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
      task = await api(`/tasks/${encodeURIComponent(taskId)}`);
      try {
        renderTrace((await api(`/logs/${encodeURIComponent(taskId)}`)).logs || []);
      } catch (_) { /* trace is cosmetic; keep polling the task */ }
    }

    const finalLogs = (await api(`/logs/${encodeURIComponent(taskId)}`)).logs || [];
    renderTrace(finalLogs);
    renderAgents(task.output_data || {});
    $("answer").innerHTML = formatAnswer(task.output_data?.final_answer);

    if (task.status === "failed") {
      $("errors").textContent = `Task failed: ${(task.errors || []).join("; ") || "unknown error"}`;
      setStatus("Failed", "error");
    } else {
      setStatus("Complete");
    }
    await loadHealth();
  } catch (error) {
    setStatus(error.message, "error");
    $("errors").textContent = error.message;
    setExtractStatus(`Could not prepare document: ${error.message}`, "error");
  } finally {
    button.disabled = false;
  }
}

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    $("query").value = chip.dataset.query || "";
    $("query").focus();
  });
});
$("pdf").addEventListener("change", updateFileLabel);
$("run").addEventListener("click", run);
$("query").addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") run();
});
updateFileLabel();
loadHealth();
