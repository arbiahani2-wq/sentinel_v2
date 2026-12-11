"""Self-contained supervision and human-approval web UI."""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SentinelIOps Console — Supervised AIOps Control Room</title>
  <style>
    :root {
      --bg: #090d16;
      --surface: #101726;
      --surface-2: #161f33;
      --surface-3: #1c2842;
      --border: #24314c;
      --border-strong: #394d78;
      --text: #edf2fb;
      --muted: #9aa9c9;
      --accent: #3b82f6;
      --accent-soft: rgba(59, 130, 246, 0.14);
      --ok: #10b981;
      --ok-soft: rgba(16, 185, 129, 0.14);
      --warn: #f59e0b;
      --warn-soft: rgba(245, 158, 11, 0.14);
      --err: #ef4444;
      --err-soft: rgba(239, 68, 68, 0.14);
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      --radius: 12px;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      font-family: var(--sans);
      background:
        radial-gradient(1200px 500px at 12% -10%, rgba(59, 130, 246, 0.11), transparent),
        var(--bg);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
    }

    :focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        transition: none !important;
        animation: none !important;
      }
    }

    .topbar {
      position: sticky;
      top: 0;
      z-index: 20;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 14px;
      padding: 14px 24px;
      background: rgba(16, 23, 38, 0.92);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
    }

    .brand-group {
      display: flex;
      align-items: center;
      gap: 12px;
    }

    .brand-mark {
      width: 34px;
      height: 34px;
      border-radius: 9px;
      display: grid;
      place-items: center;
      background: linear-gradient(135deg, #2563eb, #0ea5e9);
      color: #fff;
      font-weight: 800;
      font-family: var(--mono);
      font-size: 0.9rem;
    }

    .brand-title {
      font-size: 1.05rem;
      font-weight: 700;
      letter-spacing: 0.01em;
    }

    .brand-sub {
      font-size: 0.78rem;
      color: var(--muted);
    }

    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }

    label.sr-only {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip: rect(0, 0, 0, 0);
      white-space: nowrap;
    }

    input[type="text"] {
      background: var(--bg);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 11px;
      font-size: 0.86rem;
      min-width: 210px;
    }

    input[type="text"]:hover {
      border-color: var(--border-strong);
    }

    button {
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      padding: 8px 13px;
      border-radius: 8px;
      cursor: pointer;
      font-weight: 600;
      font-size: 0.85rem;
      transition: border-color 0.15s ease, background-color 0.15s ease;
    }

    button:hover:not(:disabled) {
      border-color: var(--border-strong);
      background: var(--surface-3);
    }

    button.primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }

    button.primary:hover:not(:disabled) {
      background: #2563eb;
      border-color: #2563eb;
    }

    button.warn-btn {
      background: var(--warn-soft);
      border-color: var(--warn);
      color: #fcd34d;
    }

    button.success {
      background: var(--ok);
      border-color: var(--ok);
      color: #042217;
    }

    button.success:hover:not(:disabled) {
      background: #059669;
      border-color: #059669;
      color: #fff;
    }

    button.danger {
      background: var(--err-soft);
      border-color: var(--err);
      color: #fca5a5;
    }

    button.danger:hover:not(:disabled) {
      background: var(--err);
      color: #fff;
    }

    button:disabled {
      opacity: 0.48;
      cursor: not-allowed;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--muted);
      white-space: nowrap;
    }

    .pill.ok { color: #6ee7b7; border-color: var(--ok); background: var(--ok-soft); }
    .pill.warn { color: #fcd34d; border-color: var(--warn); background: var(--warn-soft); }
    .pill.err { color: #fca5a5; border-color: var(--err); background: var(--err-soft); }
    .pill.info { color: #93c5fd; border-color: var(--accent); background: var(--accent-soft); }

    .container {
      max-width: 1360px;
      margin: 0 auto;
      padding: 20px 24px 36px;
      display: grid;
      gap: 18px;
    }

    #banner {
      display: none;
      padding: 11px 15px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      font-size: 0.9rem;
    }

    .pipeline-strip {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
    }

    .stage-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 13px 15px;
      display: grid;
      gap: 6px;
    }

    .stage-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }

    .stage-num {
      font-family: var(--mono);
      font-size: 0.76rem;
      color: var(--muted);
    }

    .stage-title {
      font-weight: 700;
      font-size: 0.94rem;
    }

    .stage-meta {
      font-size: 0.82rem;
      color: var(--muted);
    }

    .workspace {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 310px;
      gap: 18px;
      align-items: start;
    }

    .main-col, .side-col {
      display: grid;
      gap: 18px;
      min-width: 0;
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px;
      min-width: 0;
    }

    .card-head {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 14px;
    }

    h2 {
      margin: 0;
      font-size: 1rem;
      font-weight: 700;
      letter-spacing: 0.01em;
    }

    .stack { display: grid; gap: 12px; }

    .item {
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
      display: grid;
      gap: 8px;
    }

    .row {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
      align-items: center;
    }

    .muted { color: var(--muted); font-size: 0.87rem; }

    .mono {
      font-family: var(--mono);
      font-size: 0.8rem;
      word-break: break-word;
    }

    .ai-note {
      padding: 9px 12px;
      border-radius: 8px;
      background: var(--accent-soft);
      border: 1px solid rgba(59, 130, 246, 0.35);
      font-size: 0.86rem;
      color: #dbeafe;
    }

    .table-wrap {
      overflow-x: auto;
      border: 1px solid var(--border);
      border-radius: 9px;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.84rem;
    }

    th, td {
      text-align: left;
      padding: 9px 11px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }

    th {
      background: var(--surface-2);
      color: var(--muted);
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    tr:last-child td { border-bottom: none; }

    .step-box {
      padding: 12px 14px;
      border-left: 3px solid var(--accent);
      background: rgba(9, 13, 22, 0.65);
      border-radius: 8px;
      display: grid;
      gap: 7px;
    }

    .step-box.remediation { border-left-color: var(--warn); }
    .step-box.rollback { border-left-color: var(--err); }

    .step-list {
      margin: 0;
      padding-left: 18px;
      color: var(--muted);
      font-size: 0.83rem;
    }

    .approval-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 4px;
      padding-top: 8px;
      border-top: 1px dashed var(--border);
      align-items: center;
    }

    .run-item {
      width: 100%;
      text-align: left;
      padding: 10px 12px;
      border-radius: 9px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      display: grid;
      gap: 4px;
      font-weight: 500;
    }

    .run-item.active {
      border-color: var(--accent);
      background: var(--accent-soft);
    }

    .health-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
      gap: 8px;
    }

    .health-chip {
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 0.82rem;
    }

    .check-row {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 0.82rem;
      color: var(--muted);
    }

    @media (max-width: 980px) {
      .pipeline-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .workspace { grid-template-columns: 1fr; }
    }

    @media (max-width: 600px) {
      .topbar { padding: 12px 14px; }
      .container { padding: 14px; }
      .pipeline-strip { grid-template-columns: 1fr; }
      input[type="text"] { min-width: 0; width: 100%; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand-group">
      <div class="brand-mark" aria-hidden="true">SI</div>
      <div>
        <div class="brand-title">SentinelIOps Console</div>
        <div class="brand-sub">Supervised AIOps Observability &amp; Human-Gated Remediation</div>
      </div>
    </div>
    <div class="controls">
      <span id="monitor-pill" class="pill">Monitor: ...</span>
      <button id="monitor-toggle" onclick="toggleMonitor()">Start Monitor</button>
      <label class="sr-only" for="approver-input">Operator ID</label>
      <input
        id="approver-input"
        type="text"
        placeholder="Operator ID (e.g. operator@sentinelops)"
      />
      <button id="btn-dry" class="primary" onclick="triggerScan('dry_run')">Scan DRY_RUN</button>
      <button id="btn-live" class="warn-btn" onclick="triggerScan('live')">Scan LIVE</button>
      <button onclick="refreshAll()">Refresh</button>
      <label class="check-row">
        <input id="auto-refresh" type="checkbox" checked onchange="syncAutoRefresh()" />
        Auto 10s
      </label>
    </div>
  </header>

  <main class="container">
    <div id="banner" role="status" aria-live="polite"></div>

    <section class="pipeline-strip" id="pipeline-strip" aria-label="Pipeline stages"></section>

    <div class="workspace">
      <div class="main-col">
        <section class="card">
          <div class="card-head">
            <h2>Detected Anomalies</h2>
            <span id="anomaly-count-pill" class="pill">0 anomalies</span>
          </div>
          <div id="anomalies-box">
            <div class="muted">Run a scan to collect Prometheus metrics and anomalies.</div>
          </div>
        </section>

        <section class="card">
          <div class="card-head">
            <h2>Diagnostic Hypotheses &amp; Evidence</h2>
            <span id="diag-status-pill" class="pill">idle</span>
          </div>
          <div id="hypotheses-list" class="stack">
            <div class="muted">No diagnostic hypotheses recorded yet.</div>
          </div>
        </section>

        <section class="card">
          <div class="card-head">
            <h2>Runbooks &amp; Human Approval</h2>
            <span id="exec-status-pill" class="pill">none</span>
          </div>
          <div id="runbooks-list" class="stack">
            <div class="muted">No runbooks available.</div>
          </div>
        </section>
      </div>

      <aside class="side-col">
        <section class="card">
          <div class="card-head">
            <h2>Infrastructure Health</h2>
            <span id="infra-pill" class="pill">unknown</span>
          </div>
          <div id="health-box" class="health-grid">
            <div class="muted">Loading health...</div>
          </div>
        </section>

        <section class="card">
          <div class="card-head">
            <h2>Recent Pipeline Runs</h2>
            <span id="runs-count-pill" class="pill">0</span>
          </div>
          <div id="runs-list" class="stack">
            <div class="muted">No persisted runs yet.</div>
          </div>
        </section>
      </aside>
    </div>
  </main>

  <script>
    const OK_STATES = [
      "success", "healthy", "verified", "ready_for_review", "ok",
      "dry_run", "findings", "no_anomalies", "succeeded", "available"
    ];
    const WARN_STATES = [
      "degraded", "awaiting_approval", "partial", "unknown",
      "inconclusive", "fallback", "high", "medium"
    ];
    const ERR_STATES = [
      "failed", "blocked", "unhealthy", "not_verified",
      "approval_rejected", "critical"
    ];

    let monitorRunning = false;
    let selectedRunId = null;
    let cachedRuns = [];
    let autoTimer = null;

    function pillClass(status) {
      const s = String(status || "").toLowerCase();
      if (OK_STATES.includes(s)) return "ok";
      if (WARN_STATES.includes(s)) return "warn";
      if (ERR_STATES.includes(s)) return "err";
      return "";
    }

    function makeEl(tag, cls, text) {
      const el = document.createElement(tag);
      if (cls) el.className = cls;
      if (text !== undefined && text !== null) el.textContent = text;
      return el;
    }

    function showBanner(msg, tone) {
      const el = document.getElementById("banner");
      el.textContent = msg;
      el.style.display = "block";
      if (tone === "err") el.style.borderColor = "var(--err)";
      else if (tone === "warn") el.style.borderColor = "var(--warn)";
      else el.style.borderColor = "var(--ok)";
    }

    function setBusy(busy) {
      document.getElementById("btn-dry").disabled = busy;
      document.getElementById("btn-live").disabled = busy;
    }

    function fmtTime(iso) {
      if (!iso) return "-";
      const d = new Date(iso);
      return Number.isNaN(d.getTime()) ? iso : d.toLocaleTimeString();
    }

    async function apiJson(path, options) {
      const resp = await fetch(path, options);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || resp.statusText || "Request failed");
      return data;
    }

    async function toggleMonitor() {
      const action = monitorRunning ? "stop" : "start";
      try {
        const status = await apiJson("/api/v1/monitor/" + action, { method: "POST" });
        monitorRunning = Boolean(status.running);
        showBanner("Monitor " + (monitorRunning ? "started" : "stopped") + ".", "ok");
        await refreshAll();
      } catch (err) {
        showBanner("Monitor toggle failed: " + err.message, "err");
      }
    }

    async function triggerScan(mode) {
      setBusy(true);
      try {
        showBanner("Running 4-stage pipeline in " + mode.toUpperCase() + " mode...", "warn");
        const report = await apiJson("/api/v1/pipeline/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode })
        });
        selectedRunId = report.run_id;
        showBanner("Pipeline " + report.run_id.slice(0, 8) + " finished: " + report.status, "ok");
        await refreshAll();
      } catch (err) {
        showBanner("Scan failed: " + err.message, "err");
      } finally {
        setBusy(false);
      }
    }

    async function submitDecision(runbookId, stepId, outcome) {
      const input = document.getElementById("approver-input");
      const approver = input.value.trim();
      if (!approver) {
        input.focus();
        showBanner("Enter an authorized Operator ID in the top bar before deciding.", "err");
        return;
      }
      const reasonEl = document.getElementById("reason-" + runbookId + "-" + stepId);
      const reason = reasonEl ? reasonEl.value.trim() : "";
      try {
        showBanner("Submitting " + outcome + " for " + stepId + "...", "warn");
        const updated = await apiJson("/api/v1/runbooks/" + runbookId + "/decision", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            step_id: stepId,
            outcome: outcome,
            decided_by: approver,
            reason: reason || null
          })
        });
        selectedRunId = updated.run_id;
        showBanner("Decision recorded. Pipeline status: " + updated.status, "ok");
        await refreshAll();
      } catch (err) {
        showBanner("Decision rejected by server: " + err.message, "err");
      }
    }

    function renderMonitorHeader(health) {
      monitorRunning = Boolean(health.monitor.running);
      const mon = document.getElementById("monitor-pill");
      const state = monitorRunning ? "RUNNING" : "IDLE";
      mon.textContent = "Monitor: " + state + " (" + health.monitor.run_count + ")";
      mon.className = "pill " + (monitorRunning ? "ok" : "");
      const toggle = document.getElementById("monitor-toggle");
      toggle.disabled = !health.monitor.configured;
      toggle.textContent = monitorRunning ? "Stop Monitor" : "Start Monitor";
    }

    function renderPipelineStrip(run) {
      const strip = document.getElementById("pipeline-strip");
      strip.replaceChildren();

      const a1 = run && run.anomaly_report;
      const a2 = run && run.diagnostic_report;
      const a3 = run && run.runbooks ? run.runbooks : [];
      const a4 = run && run.executor_control_report;

      const stages = [
        {
          num: "AGENT 01",
          title: "Anomaly Detector",
          status: a1 ? a1.execution_status : "idle",
          meta: a1
            ? a1.anomaly_count + " anomaly(ies) | " + a1.duration_ms.toFixed(1) + " ms"
            : "Awaiting metrics collection"
        },
        {
          num: "AGENT 02",
          title: "Diagnostician",
          status: a2 ? a2.diagnostic_status : "idle",
          meta: a2
            ? a2.hypotheses.length + " hypothesis(es) | LLM: " + a2.enrichment_status
            : "Awaiting anomaly report"
        },
        {
          num: "AGENT 03",
          title: "Runbook Generator",
          status: a3.length ? a3[0].status : (a2 ? "empty" : "idle"),
          meta: a3.length
            ? a3.length + " runbook(s) | LLM: " + a3[0].enrichment_status
            : "No runbooks generated"
        },
        {
          num: "AGENT 04",
          title: "Executor-Control",
          status: a4 ? a4.execution_report.status : "idle",
          meta: a4 && a4.verification_report
            ? "Verify: " + a4.verification_report.overall_status
            : (a4 ? "Mode: " + a4.execution_report.mode : "No execution run")
        }
      ];

      for (const s of stages) {
        const card = makeEl("div", "stage-card");
        const head = makeEl("div", "stage-head");
        head.appendChild(makeEl("span", "stage-num", s.num));
        head.appendChild(makeEl("span", "pill " + pillClass(s.status), s.status));
        card.appendChild(head);
        card.appendChild(makeEl("div", "stage-title", s.title));
        card.appendChild(makeEl("div", "stage-meta", s.meta));
        strip.appendChild(card);
      }
    }

    function renderAnomalies(run) {
      const box = document.getElementById("anomalies-box");
      const pill = document.getElementById("anomaly-count-pill");
      box.replaceChildren();
      const anomalies = run && run.anomaly_report ? run.anomaly_report.anomalies : [];
      pill.textContent = anomalies.length + " anomalies";
      pill.className = "pill " + (anomalies.length ? "warn" : "ok");

      if (!anomalies.length) {
        box.appendChild(makeEl("div", "muted", "No anomalies detected in the selected run."));
        return;
      }

      const wrap = makeEl("div", "table-wrap");
      const table = makeEl("table");
      const thead = makeEl("thead");
      const hrow = makeEl("tr");
      for (const col of ["Severity", "Resource", "Metric", "Observed", "Method"]) {
        hrow.appendChild(makeEl("th", "", col));
      }
      thead.appendChild(hrow);
      table.appendChild(thead);

      const tbody = makeEl("tbody");
      for (const a of anomalies) {
        const tr = makeEl("tr");
        const sevCell = makeEl("td");
        sevCell.appendChild(makeEl("span", "pill " + pillClass(a.severity), a.severity));
        tr.appendChild(sevCell);
        tr.appendChild(makeEl("td", "mono", a.resource_type + ":" + a.resource_name));
        tr.appendChild(makeEl("td", "mono", a.metric_name));
        tr.appendChild(makeEl("td", "mono", Number(a.observed_value).toFixed(3)));
        tr.appendChild(makeEl("td", "", a.detection_method));
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      wrap.appendChild(table);
      box.appendChild(wrap);
    }

    function renderHypotheses(run) {
      const container = document.getElementById("hypotheses-list");
      const pill = document.getElementById("diag-status-pill");
      container.replaceChildren();
      const diag = run ? run.diagnostic_report : null;
      const hypotheses = diag ? diag.hypotheses : [];

      pill.textContent = diag ? diag.diagnostic_status : "idle";
      pill.className = "pill " + (diag ? pillClass(diag.diagnostic_status) : "");

      if (!hypotheses.length) {
        container.appendChild(makeEl("div", "muted", "No diagnostic hypotheses recorded yet."));
        return;
      }

      const explainMap = new Map();
      if (diag && diag.enrichment) {
        if (diag.enrichment.summary) {
          container.appendChild(
            makeEl("div", "ai-note", "Ollama Diagnostic Summary: " + diag.enrichment.summary)
          );
        }
        for (const item of diag.enrichment.hypothesis_explanations || []) {
          explainMap.set(item.hypothesis_id, item.explanation);
        }
      }

      for (const h of hypotheses) {
        const box = makeEl("div", "item");
        const top = makeEl("div", "row");
        top.appendChild(makeEl("strong", "", h.code + " — " + h.title));
        top.appendChild(
          makeEl("span", "pill " + pillClass(h.confidence), "Confidence: " + h.confidence)
        );
        box.appendChild(top);
        box.appendChild(makeEl("div", "muted", h.summary));

        const aiExplain = explainMap.get(h.hypothesis_id);
        if (aiExplain) {
          box.appendChild(makeEl("div", "ai-note", "Ollama: " + aiExplain));
        }
        if (h.affected_resources && h.affected_resources.length) {
          box.appendChild(makeEl("div", "mono", "Targets: " + h.affected_resources.join(", ")));
        }
        if (h.evidence && h.evidence.length) {
          const ul = makeEl("ul", "step-list");
          for (const ev of h.evidence.slice(0, 4)) {
            ul.appendChild(makeEl("li", "", "[" + ev.source + "] " + ev.description));
          }
          box.appendChild(ul);
        }
        container.appendChild(box);
      }
    }

    function renderRunbooks(run) {
      const container = document.getElementById("runbooks-list");
      const execPill = document.getElementById("exec-status-pill");
      container.replaceChildren();
      const runbooks = run ? run.runbooks : [];
      const ctrl = run ? run.executor_control_report : null;
      const execReport = ctrl ? ctrl.execution_report : null;
      const verifReport = ctrl ? ctrl.verification_report : null;

      execPill.textContent = execReport ? execReport.status : "none";
      execPill.className = "pill " + (execReport ? pillClass(execReport.status) : "");

      if (!runbooks.length) {
        container.appendChild(makeEl("div", "muted", "No runbooks available for this run."));
        return;
      }

      const stepExecMap = new Map();
      if (execReport && execReport.step_results) {
        for (const sr of execReport.step_results) {
          stepExecMap.set(sr.runbook_id + ":" + sr.step_id, sr);
        }
      }

      for (const rb of runbooks) {
        const box = makeEl("div", "item");
        const top = makeEl("div", "row");
        top.appendChild(
          makeEl("strong", "", rb.hypothesis.code + " (" + rb.runbook_id.slice(0, 8) + ")")
        );
        const pills = makeEl("div", "controls");
        pills.appendChild(makeEl("span", "pill " + pillClass(rb.status), rb.status));
        pills.appendChild(makeEl("span", "pill " + pillClass(rb.overall_risk), rb.overall_risk));
        top.appendChild(pills);
        box.appendChild(top);

        if (rb.enrichment && rb.enrichment.summary) {
          box.appendChild(makeEl("div", "muted", "Summary: " + rb.enrichment.summary));
        }

        const stepExplainMap = new Map();
        if (rb.enrichment && rb.enrichment.step_explanations) {
          for (const item of rb.enrichment.step_explanations) {
            stepExplainMap.set(item.step_id, item.explanation);
          }
        }
        if (rb.blockers && rb.blockers.length) {
          box.appendChild(makeEl("div", "muted", "Blockers: " + rb.blockers.join(" | ")));
        }

        for (const step of rb.steps) {
          const sbox = makeEl("div", "step-box " + step.step_type);
          const srow = makeEl("div", "row");
          const stepTitle = step.step_id + " — " + step.title + " [" + step.step_type + "]";
          srow.appendChild(makeEl("strong", "", stepTitle));
          const sr = stepExecMap.get(rb.runbook_id + ":" + step.step_id);
          if (sr) {
            srow.appendChild(makeEl("span", "pill " + pillClass(sr.status), sr.status));
          }
          sbox.appendChild(srow);

          const aiNote = stepExplainMap.get(step.step_id);
          if (aiNote) {
            sbox.appendChild(makeEl("div", "ai-note", "Ollama: " + aiNote));
          }
          if (step.action_ref) {
            sbox.appendChild(makeEl("div", "mono", "action_ref: " + step.action_ref));
          }
          if (sr && sr.intent_fingerprint) {
            sbox.appendChild(
              makeEl("div", "mono", "fingerprint: " + sr.intent_fingerprint.slice(0, 16) + "...")
            );
          }
          if (sr && (sr.output_summary || sr.error)) {
            sbox.appendChild(makeEl("div", "muted", sr.output_summary || sr.error));
          }

          const canDecide =
            rb.status === "ready_for_review" &&
            step.action_ref &&
            (!sr || ["awaiting_approval", "dry_run"].includes(sr.status));

          if (canDecide) {
            const bar = makeEl("div", "approval-bar");
            const reason = makeEl("input");
            reason.type = "text";
            reason.id = "reason-" + rb.runbook_id + "-" + step.step_id;
            reason.placeholder = "Approval/rejection reason (optional)";
            reason.setAttribute("aria-label", "Reason for " + step.step_id);
            const approveBtn = makeEl("button", "success", "Approve & Execute LIVE");
            approveBtn.onclick = () => submitDecision(rb.runbook_id, step.step_id, "approved");
            const rejectBtn = makeEl("button", "danger", "Reject");
            rejectBtn.onclick = () => submitDecision(rb.runbook_id, step.step_id, "rejected");
            bar.appendChild(reason);
            bar.appendChild(approveBtn);
            bar.appendChild(rejectBtn);
            sbox.appendChild(bar);
          }
          box.appendChild(sbox);
        }

        if (verifReport) {
          box.appendChild(
            makeEl(
              "div",
              "muted",
              "Post-execution verification: " + verifReport.overall_status
            )
          );
        }
        container.appendChild(box);
      }
    }

    function renderInfraHealth(health) {
      const box = document.getElementById("health-box");
      const pill = document.getElementById("infra-pill");
      box.replaceChildren();

      const infra = health.infrastructure;
      if (!infra) {
        pill.textContent = "unavailable";
        pill.className = "pill";
        box.appendChild(
          makeEl("div", "muted", "Infrastructure probe unavailable (Prometheus/Docker offline).")
        );
        return;
      }

      pill.textContent = infra.overall_status;
      pill.className = "pill " + pillClass(infra.overall_status);
      const entries = Object.entries(infra.components || {});
      if (!entries.length) {
        box.appendChild(makeEl("div", "muted", "No components reported."));
        return;
      }
      for (const [name, check] of entries) {
        const chip = makeEl("div", "health-chip");
        chip.appendChild(makeEl("span", "mono", name));
        chip.appendChild(makeEl("span", "pill " + pillClass(check.status), check.status));
        box.appendChild(chip);
      }
    }

    function renderRunsList(runs) {
      const list = document.getElementById("runs-list");
      const countPill = document.getElementById("runs-count-pill");
      list.replaceChildren();
      countPill.textContent = String(runs.length);

      if (!runs.length) {
        list.appendChild(makeEl("div", "muted", "No persisted runs yet."));
        return;
      }

      for (const run of runs) {
        const btn = makeEl(
          "button",
          "run-item" + (run.run_id === selectedRunId ? " active" : "")
        );
        btn.onclick = () => {
          selectedRunId = run.run_id;
          renderSelectedRun();
          renderRunsList(cachedRuns);
        };
        const top = makeEl("div", "row");
        top.appendChild(makeEl("span", "mono", run.run_id.slice(0, 8)));
        top.appendChild(makeEl("span", "pill " + pillClass(run.status), run.status));
        btn.appendChild(top);
        const anomalies = run.anomaly_report ? run.anomaly_report.anomaly_count : 0;
        btn.appendChild(
          makeEl("span", "muted", fmtTime(run.started_at) + " | " + anomalies + " anomaly(ies)")
        );
        list.appendChild(btn);
      }
    }

    function renderSelectedRun() {
      const current = cachedRuns.find((r) => r.run_id === selectedRunId) || cachedRuns[0] || null;
      if (current) selectedRunId = current.run_id;
      renderPipelineStrip(current);
      renderAnomalies(current);
      renderHypotheses(current);
      renderRunbooks(current);
    }

    function syncAutoRefresh() {
      if (autoTimer) {
        clearInterval(autoTimer);
        autoTimer = null;
      }
      if (document.getElementById("auto-refresh").checked) {
        autoTimer = setInterval(refreshAll, 10000);
      }
    }

    async function refreshAll() {
      try {
        const [health, runs] = await Promise.all([
          apiJson("/health"),
          apiJson("/api/v1/pipelines?limit=15")
        ]);
        cachedRuns = runs;
        renderMonitorHeader(health);
        renderInfraHealth(health);
        renderSelectedRun();
        renderRunsList(cachedRuns);
      } catch (err) {
        showBanner("Refresh failed: " + err.message, "err");
      }
    }

    syncAutoRefresh();
    refreshAll();
  </script>
</body>
</html>
"""
