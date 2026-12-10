const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const state = {
  view: "overview",
  overview: null,
  conversations: [],
  selectedConversation: null,
  searchQuery: "",
  provider: "",
  memoryRuns: [],
  selectedRun: null,
  memoryFiles: [],
  selectedFile: null,
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}
function csrfToken() {
  return document.querySelector('meta[name="csrf-token"]')?.content || "";
}
async function api(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes((options.method || "GET").toUpperCase())) {
    headers.set("X-CSRF-Token", csrfToken());
  }
  const response = await fetch(url, { ...options, headers, credentials: "same-origin" });
  let data = {};
  try { data = await response.json(); } catch { /* Empty or non-JSON response. */ }
  if (!response.ok) throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  return data;
}
let toastTimer;
function toast(message, type = "") {
  const node = $("#toast");
  node.textContent = message;
  node.className = `toast show ${type}`.trim();
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.className = "toast"; }, 3600);
}
function fmtDate(value) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}
function shortDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
function prettyNumber(value) {
  return new Intl.NumberFormat().format(Number(value || 0));
}
function navigate(view) {
  state.view = view;
  $$(".view").forEach(node => node.classList.toggle("active", node.id === `${view}-view`));
  $$(".nav-item").forEach(node => node.classList.toggle("active", node.dataset.view === view));
  $("#page-crumb").textContent = ({ overview: "Overview", conversations: "Conversations", memory: "Memory review" })[view] || "Overview";
  if (view === "conversations") loadConversations();
  if (view === "memory") loadMemoryRuns();
}
function setFeedback(message, type = "") {
  const node = $("#import-feedback");
  node.textContent = message;
  node.className = `inline-feedback ${type}`.trim();
}
function renderSources(sources) {
  const root = $("#source-list");
  if (!sources?.length) {
    root.innerHTML = '<div class="empty-state compact">No imported sources yet. Start with a ChatGPT export or your local Hermes history.</div>';
    return;
  }
  root.innerHTML = sources.map(source => {
    const provider = esc(source.provider);
    const isHermes = source.provider === "hermes";
    return `<div class="source-row">
      <span class="source-icon ${isHermes ? "hermes" : ""}">${isHermes ? "H" : "C"}</span>
      <div class="source-meta"><strong>${provider}</strong><small>${prettyNumber(source.conversations)} conversations · last import ${esc(shortDate(source.last_imported_at))}</small></div>
      <span class="source-count">${prettyNumber(source.messages)}</span>
    </div>`;
  }).join("");
}
function renderRecent(items) {
  const root = $("#recent-list");
  if (!items?.length) {
    root.innerHTML = '<div class="empty-state">Your conversations will appear here after import.</div>';
    return;
  }
  root.innerHTML = items.map(item => {
    const isHermes = item.provider === "hermes";
    return `<button class="recent-row" data-provider="${esc(item.provider)}" data-id="${esc(item.external_id)}">
      <span class="recent-source ${isHermes ? "hermes" : ""}">${isHermes ? "H" : "C"}</span>
      <span class="recent-meta"><span class="recent-title">${esc(item.title || "Untitled conversation")}</span><span class="recent-sub">${esc(item.provider)} · ${esc(item.external_id)}</span></span>
      <span class="recent-date">${esc(shortDate(item.updated_at || item.imported_at))}</span>
    </button>`;
  }).join("");
  $$(".recent-row", root).forEach(button => button.addEventListener("click", () => openConversation(button.dataset.provider, button.dataset.id)));
}
async function loadOverview() {
  try {
    const data = await api("/api/overview");
    state.overview = data;
    state.memoryRuns = data.memory_runs || [];
    $("#stat-conversations").textContent = prettyNumber(data.stats.conversations);
    const searchableMessages = (data.providers || []).reduce((sum, source) => sum + Number(source.searchable_messages || 0), 0);
    $("#stat-messages").textContent = prettyNumber(searchableMessages);
    $("#stat-versions").textContent = prettyNumber(data.stats.source_versions);
    const pending = state.memoryRuns.reduce((sum, run) => sum + Number(run.pending_count || 0), 0);
    $("#stat-pending").textContent = prettyNumber(pending);
    $("#review-count").textContent = String(pending);
    $("#db-location").textContent = data.database_path;
    renderSources(data.providers);
    renderRecent(data.recent);
    if (state.view === "memory") renderMemoryRuns();
  } catch (error) {
    toast(error.message, "error");
  }
}
async function runImport(kind, file) {
  const feedback = kind === "chatgpt" ? "Reading and importing your ChatGPT export…" : "Reading Hermes active session history…";
  setFeedback(feedback);
  const buttons = [$("#hermes-import"), $("#hermes-import-modal")].filter(Boolean);
  buttons.forEach(button => { button.disabled = true; });
  try {
    let data;
    if (kind === "chatgpt") {
      const form = new FormData();
      form.append("file", file);
      data = await api("/api/import/chatgpt", { method: "POST", body: form });
    } else {
      data = await api("/api/import/hermes", { method: "POST", body: "{}" });
    }
    const added = data.inserted_or_updated ?? data.inserted ?? 0;
    const unchanged = data.unchanged ?? 0;
    const count = data.total_conversations ?? data.total_sessions ?? data.conversations ?? added;
    const message = `Import complete · ${prettyNumber(added)} added or updated · ${prettyNumber(unchanged)} unchanged`;
    setFeedback(message, "success");
    toast(`${message}. ${prettyNumber(count)} source records checked.`);
    await loadOverview();
    if (state.view === "conversations") await loadConversations();
  } catch (error) {
    setFeedback(error.message, "error");
    toast(error.message, "error");
  } finally {
    buttons.forEach(button => { button.disabled = false; });
    $("#chatgpt-file").value = "";
  }
}
async function loadConversations() {
  const root = $("#conversation-results");
  root.innerHTML = '<div class="loading">Searching your archive…</div>';
  const params = new URLSearchParams();
  const query = $("#conversation-search").value.trim();
  const provider = $("#provider-filter").value;
  if (query) params.set("q", query);
  if (provider) params.set("provider", provider);
  try {
    const data = await api(`/api/conversations?${params.toString()}`);
    state.conversations = data.results || [];
    if (!state.conversations.length) {
      root.innerHTML = '<div class="empty-state">No matches. Try a different phrase or import another source.</div>';
      return;
    }
    const label = query ? "SEARCH RESULTS" : "RECENT CONVERSATIONS";
    root.innerHTML = `<div class="result-count">${label} · ${state.conversations.length}</div>` + state.conversations.map((item, index) => {
      const title = item.title || "Untitled conversation";
      const excerpt = item.excerpt || item.preview || "";
      return `<button class="result-item ${state.selectedConversation?.provider === item.provider && state.selectedConversation?.external_id === item.external_id ? "selected" : ""}" data-index="${index}">
        <span class="result-title">${esc(title)}</span>
        <span class="result-excerpt">${esc(excerpt)}</span>
        <span class="result-footer"><span class="provider-tag">${esc(item.provider)}</span><span>${esc(shortDate(item.updated_at || item.imported_at))}</span></span>
      </button>`;
    }).join("");
    $$(".result-item", root).forEach(button => button.addEventListener("click", () => {
      const item = state.conversations[Number(button.dataset.index)];
      openConversation(item.provider, item.external_id);
      $$(".result-item", root).forEach(node => node.classList.toggle("selected", node === button));
    }));
    if (!query && !provider && !state.selectedConversation) {
      // Results remain a list until the user chooses one.
    }
  } catch (error) {
    root.innerHTML = `<div class="empty-state">${esc(error.message)}</div>`;
  }
}
async function openConversation(provider, id) {
  navigateWithoutLoading("conversations");
  $("#conversation-detail").innerHTML = '<div class="loading">Opening conversation…</div>';
  try {
    const data = await api(`/api/conversations/${encodeURIComponent(provider)}/${encodeURIComponent(id)}`);
    state.selectedConversation = { provider, external_id: id };
    const messages = data.messages || [];
    $("#conversation-detail").innerHTML = `
      <div class="detail-heading"><div><p class="eyebrow">${esc(data.provider)} · SOURCE CONVERSATION</p><h2>${esc(data.title || "Untitled conversation")}</h2><div class="detail-meta">${esc(data.conversation_id)} · ${prettyNumber(data.total_messages)} visible messages</div></div><span class="provider-tag">${esc(data.provider)}</span></div>
      <div class="message-list">${messages.map(message => `<article class="message ${message.role === "assistant" ? "assistant" : ""}">
        <div class="message-head"><span>${esc(message.role)}</span><span class="message-time">${esc(fmtDate(message.created_at))}</span></div>
        <div class="message-content">${esc(message.content)}</div>
        <div class="source-id">message id: ${esc(message.message_id)}</div>
      </article>`).join("") || '<div class="empty-state">No visible messages in this conversation.</div>'}</div>
      ${data.has_more ? `<div class="detail-meta">Showing ${messages.length} of ${data.total_messages} messages. Use the API pagination for older pages.</div>` : ""}
    `;
  } catch (error) {
    $("#conversation-detail").innerHTML = `<div class="empty-state">${esc(error.message)}</div>`;
  }
}
function navigateWithoutLoading(view) {
  state.view = view;
  $$(".view").forEach(node => node.classList.toggle("active", node.id === `${view}-view`));
  $$(".nav-item").forEach(node => node.classList.toggle("active", node.dataset.view === view));
  $("#page-crumb").textContent = "Conversations";
}
async function loadMemoryRuns() {
  try {
    const data = await api("/api/memory/runs");
    state.memoryRuns = data.runs || [];
    const pending = state.memoryRuns.reduce((sum, run) => sum + Number(run.pending_count || 0), 0);
    $("#review-count").textContent = String(pending);
    $("#stat-pending").textContent = prettyNumber(pending);
    renderMemoryRuns();
  } catch (error) {
    $("#memory-runs").innerHTML = `<div class="empty-state compact">${esc(error.message)}</div>`;
  }
}
async function prepareMemoryBatch() {
  const button = $("#prepare-memory");
  if (!button || button.disabled) return;
  button.disabled = true;
  button.textContent = "Preparing…";
  try {
    const result = await api("/api/memory/prepare?limit=5", { method: "POST", body: "{}" });
    await loadMemoryRuns();
    const prompt = typeof result.executor_prompt === "string" ? result.executor_prompt : "";
    const workspace = $("#review-workspace");
    if (prompt) {
      workspace.innerHTML = `
        <div class="review-panel-head"><div><p class="eyebrow">NEXT STEP · HERMES</p><h2>Memory batch prepared</h2><div class="detail-meta">${prettyNumber(result.conversation_count || 0)} source conversations · ${esc(result.run_id || "")}</div></div><span class="mini-badge pending">Not executed</span></div>
        <p class="panel-copy">The source-linked jobs are ready. Copy this prompt into Hermes to generate draft memory files. AI Brain has not executed an agent or saved any memories.</p>
        <textarea id="memory-executor-prompt" class="memory-editor" readonly rows="12">${esc(prompt)}</textarea>
        <div class="editor-actions"><button id="copy-memory-prompt" class="button button-primary button-small">Copy prompt for Hermes</button></div>
      `;
      $("#copy-memory-prompt").addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(prompt);
          toast("Prompt copied. Paste it into Hermes to continue.");
        } catch {
          $("#memory-executor-prompt").focus();
          $("#memory-executor-prompt").select();
          toast("Select and copy the prompt, then paste it into Hermes.");
        }
      });
    } else {
      workspace.innerHTML = '<div class="empty-state">The batch was prepared, but MemU did not return an executor prompt. Check the local MemU run before continuing.</div>';
    }
    toast("Memory batch prepared. Nothing has been executed or committed.");
  } catch (error) {
    toast(error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "Prepare memories";
  }
}
function renderMemoryRuns() {
  const root = $("#memory-runs");
  if (!state.memoryRuns.length) {
    root.innerHTML = '<div class="empty-state compact">No memory drafts yet. Import ChatGPT or Hermes conversations, then choose Prepare memories.</div>';
    return;
  }
  root.innerHTML = state.memoryRuns.map(run => {
    const active = state.selectedRun === run.run_id;
    const status = run.status === "prepared" ? "Review in progress" : run.status.replaceAll("_", " ");
    return `<button class="run-card ${active ? "selected" : ""}" data-run="${esc(run.run_id)}">
      <strong>${esc(run.run_id)}</strong><small>${esc(fmtDate(run.created_at))} · ${prettyNumber(run.conversation_count)} source conversations</small>
      <div class="run-badges"><span class="mini-badge pending">${prettyNumber(run.pending_count || 0)} pending</span><span class="mini-badge approved">${prettyNumber(run.approved_count || 0)} approved</span><span class="mini-badge rejected">${prettyNumber(run.rejected_count || 0)} rejected</span></div>
      <small>${esc(status)} · ${prettyNumber(run.file_count || 0)} files</small>
    </button>`;
  }).join("");
  $$(".run-card", root).forEach(button => button.addEventListener("click", () => selectMemoryRun(button.dataset.run)));
  if (state.selectedRun && !state.memoryRuns.some(run => run.run_id === state.selectedRun)) state.selectedRun = null;
}
async function selectMemoryRun(runId) {
  state.selectedRun = runId;
  renderMemoryRuns();
  const root = $("#review-workspace");
  root.innerHTML = '<div class="loading">Loading draft memory files…</div>';
  try {
    const data = await api(`/api/memory/runs/${encodeURIComponent(runId)}/files`);
    state.memoryFiles = data.files || [];
    state.selectedFile = state.memoryFiles[0] ? `${state.memoryFiles[0].track}/${state.memoryFiles[0].name}` : null;
    renderMemoryWorkspace(data);
  } catch (error) {
    root.innerHTML = `<div class="empty-state">${esc(error.message)}</div>`;
  }
}
function renderMemoryWorkspace(data) {
  const root = $("#review-workspace");
  const run = state.memoryRuns.find(item => item.run_id === state.selectedRun);
  if (run?.status === "committed") {
    const summary = run.review_summary || {};
    const committed = run.committed_files || [];
    root.innerHTML = `
      <div class="review-panel-head"><div><p class="eyebrow">COMPLETED MEMORY BATCH</p><h2>${esc(state.selectedRun)}</h2><div class="detail-meta">Committed ${esc(fmtDate(run.created_at))}</div></div><span class="mini-badge approved">Committed</span></div>
      <div class="committed-list">${committed.map(file => `<div class="committed-item"><strong>${esc(file.track || "memory")} / ${esc(file.name || "memory file")}</strong><small>${esc(file.description || "Saved to the local MemU memory store.")}</small></div>`).join("") || '<div class="empty-state compact">MemU confirmed the commit. No file metadata was returned.</div>'}</div>
      <div class="review-decision">${prettyNumber((summary.approved || []).length)} approved · ${prettyNumber((summary.rejected || []).length)} rejected. Rejected drafts remain in the private AI Brain data folder.</div>`;
    return;
  }
  if (run?.status === "review_unavailable") {
    root.innerHTML = '<div class="empty-state">This run is marked prepared, but its local review workspace is missing or could not be read. No commit is available from this dashboard.</div>';
    return;
  }
  if (!state.memoryFiles.length) {
    root.innerHTML = `<div class="review-panel-head"><div><p class="eyebrow">MEMORY BATCH</p><h2>${esc(state.selectedRun)}</h2><div class="detail-meta">Prepared ${esc(fmtDate(run?.created_at))}</div></div><span class="mini-badge pending">No drafts yet</span></div><div class="empty-state">No Markdown files have been generated in this run yet. Run the executor prompt returned by <code>aibrain memory prepare</code> in Hermes, then refresh this page.</div>`;
    return;
  }
  const selectedKey = state.selectedFile || `${state.memoryFiles[0].track}/${state.memoryFiles[0].name}`;
  const current = state.memoryFiles.find(file => `${file.track}/${file.name}` === selectedKey) || state.memoryFiles[0];
  state.selectedFile = `${current.track}/${current.name}`;
  const pending = state.memoryFiles.filter(file => file.decision === "pending").length;
  const approved = state.memoryFiles.filter(file => file.decision === "approved").length;
  const rejected = state.memoryFiles.filter(file => file.decision === "rejected").length;
  const allReviewed = pending === 0;
  const sources = current.source_conversations || [];
  root.innerHTML = `
    <div class="review-panel-head"><div><p class="eyebrow">MEMORY BATCH</p><h2>${esc(state.selectedRun)}</h2><div class="detail-meta">${prettyNumber(sources.length)} source conversations · ${prettyNumber(state.memoryFiles.length)} draft files</div></div><div class="run-badges"><span class="mini-badge pending">${pending} pending</span><span class="mini-badge approved">${approved} approved</span><span class="mini-badge rejected">${rejected} rejected</span></div></div>
    <div class="review-file-layout">
      <div class="review-file-list">${state.memoryFiles.map(file => {
        const key = `${file.track}/${file.name}`;
        return `<button class="review-file-button ${key === state.selectedFile ? "selected" : ""}" data-file="${esc(key)}">${esc(file.name)}<small>${esc(file.track)} · ${esc(file.decision)}</small></button>`;
      }).join("")}</div>
      <div class="editor-wrap">
        <div class="editor-label"><span>${esc(current.track)} / ${esc(current.name)}</span><span>${esc(current.decision)}</span></div>
        <textarea class="memory-editor" id="memory-editor" spellcheck="true">${esc(current.content)}</textarea>
        <div class="memory-source-box"><strong>Original source conversations</strong>${sources.map(source => `<button class="memory-source-link" data-provider="${esc(source.provider)}" data-id="${esc(source.conversation_id)}">${esc(source.provider)} · ${esc(source.title || source.conversation_id)} · ${prettyNumber(source.message_count)} messages</button>`).join("") || '<span class="detail-meta">No source references recorded for this batch.</span>'}</div>
        <div class="editor-actions"><div class="editor-actions-left"><button id="save-memory" class="button button-secondary button-small">Save edits</button><button id="reject-memory" class="button button-danger button-small" ${current.decision === "rejected" ? "disabled" : ""}>Reject</button><button id="approve-memory" class="button button-success button-small" ${current.decision === "approved" ? "disabled" : ""}>Approve</button></div><div class="editor-actions-right"><button id="commit-memory" class="button button-primary button-small" ${!allReviewed || approved === 0 ? "disabled" : ""}>Commit approved files</button></div></div>
        <div class="review-decision">${allReviewed ? (approved ? "Every draft has a decision. Only approved files will be committed." : "All files are rejected. Nothing can be committed.") : "Review every file before committing. Editing a file resets its decision to pending."}</div>
      </div>
    </div>`;
  $$(".review-file-button", root).forEach(button => button.addEventListener("click", () => {
    state.selectedFile = button.dataset.file;
    renderMemoryWorkspace(data);
  }));
  $$(".memory-source-link", root).forEach(button => button.addEventListener("click", () => openConversation(button.dataset.provider, button.dataset.id)));
  $("#save-memory").addEventListener("click", saveCurrentMemory);
  $("#approve-memory").addEventListener("click", () => decideCurrentMemory("approved"));
  $("#reject-memory").addEventListener("click", () => decideCurrentMemory("rejected"));
  $("#commit-memory").addEventListener("click", commitCurrentRun);
}
function currentMemoryFile() {
  return state.memoryFiles.find(file => `${file.track}/${file.name}` === state.selectedFile);
}
async function saveCurrentMemory() {
  const file = currentMemoryFile();
  if (!file) return;
  try {
    const result = await api(`/api/memory/runs/${encodeURIComponent(state.selectedRun)}/files/${encodeURIComponent(file.track)}/${encodeURIComponent(file.name)}`, {
      method: "PUT",
      body: JSON.stringify({ content: $("#memory-editor").value })
    });
    file.content = $("#memory-editor").value;
    file.decision = "pending";
    toast("Draft saved. Its review decision was reset to pending.");
    await selectMemoryRun(state.selectedRun);
  } catch (error) { toast(error.message, "error"); }
}
async function decideCurrentMemory(decision) {
  const file = currentMemoryFile();
  if (!file) return;
  try {
    const result = await api(`/api/memory/runs/${encodeURIComponent(state.selectedRun)}/decision`, {
      method: "POST",
      body: JSON.stringify({ track: file.track, name: file.name, decision })
    });
    file.decision = result.decision;
    toast(`${file.name} marked ${decision}.`);
    await selectMemoryRun(state.selectedRun);
    await loadMemoryRuns();
  } catch (error) { toast(error.message, "error"); }
}
async function commitCurrentRun() {
  if (!confirm("Commit only the approved memory files to MemU? Rejected drafts will be kept in AI Brain's private rejected folder.")) return;
  try {
    const result = await api(`/api/memory/runs/${encodeURIComponent(state.selectedRun)}/commit`, { method: "POST", body: "{}" });
    toast(`Memory run committed. ${result.review_summary?.approved?.length || 0} file(s) approved; ${result.review_summary?.rejected?.length || 0} rejected.`);
    state.selectedRun = null;
    state.selectedFile = null;
    await loadMemoryRuns();
    $("#review-workspace").innerHTML = '<div class="detail-placeholder"><div class="placeholder-icon">✓</div><h3>Review complete</h3><p>Your approved files were committed to MemU. Rejected drafts remain in the private AI Brain archive.</p></div>';
    await loadOverview();
  } catch (error) { toast(error.message, "error"); }
}
function openImportModal() { $("#import-modal").hidden = false; }
function closeImportModal() { $("#import-modal").hidden = true; }
function bindEvents() {
  $$(".nav-item").forEach(button => button.addEventListener("click", () => navigate(button.dataset.view)));
  $$("[data-view]").filter(node => !node.classList.contains("nav-item")).forEach(button => button.addEventListener("click", () => navigate(button.dataset.view)));
  $$('[data-action="open-import"]').forEach(button => button.addEventListener("click", openImportModal));
  $$('[data-action="close-import"]').forEach(button => button.addEventListener("click", closeImportModal));
  $("#import-modal").addEventListener("click", event => { if (event.target.id === "import-modal") closeImportModal(); });
  $("#chatgpt-file").addEventListener("change", async event => {
    const file = event.target.files?.[0];
    if (file) { closeImportModal(); await runImport("chatgpt", file); }
  });
  $("#hermes-import").addEventListener("click", () => runImport("hermes"));
  $("#hermes-import-modal").addEventListener("click", () => { closeImportModal(); runImport("hermes"); });
  $("#prepare-memory").addEventListener("click", prepareMemoryBatch);
  $("#refresh-button").addEventListener("click", async () => {
    await loadOverview();
    if (state.view === "conversations") await loadConversations();
    if (state.view === "memory") await loadMemoryRuns();
    toast("Dashboard refreshed.");
  });
  $("#conversation-search").addEventListener("keydown", event => {
    if (event.key === "Enter") loadConversations();
  });
  $("#provider-filter").addEventListener("change", loadConversations);
}
document.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  await loadOverview();
});
