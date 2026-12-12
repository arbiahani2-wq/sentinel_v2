"""Multi-page, structured operator web UI for SentinelIOps."""

from typing import Literal

PageName = Literal["overview", "approvals", "diagnostics", "history"]

_NAV_ITEMS: tuple[tuple[PageName, str, str], ...] = (
    ("overview", "/", "Overview"),
    ("approvals", "/approvals", "Approvals"),
    ("diagnostics", "/diagnostics", "Diagnostics & Runbooks"),
    ("history", "/history", "History"),
)


def render_page(active_page: PageName = "overview") -> str:
    """Render one focused page of the SentinelIOps operator console."""

    nav_links = "\n".join(
        f'      <a class="nav-link{" active" if key == active_page else ""}" '
        f'href="{href}">{label}</a>'
        for key, href, label in _NAV_ITEMS
    )

    return _HTML_TEMPLATE.replace("__NAV_LINKS__", nav_links).replace(
        "__ACTIVE_PAGE__",
        active_page,
    )


_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SentinelIOps Console</title>
  <style>
    :root {
      --bg: #f4f6f9;
      --surface: #ffffff;
      --surface-soft: #f8fafc;
      --border: #e2e8f0;
      --border-strong: #cbd5e1;
      --text: #0f172a;
      --muted: #475569;
      --primary: #2563eb;
      --primary-hover: #1d4ed8;
      --primary-soft: #eff6ff;
      --ok: #059669;
      --ok-soft: #ecfdf5;
      --warn: #d97706;
      --warn-soft: #fffbeb;
      --err: #dc2626;
      --err-soft: #fef2f2;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      --radius: 12px;
      --shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      font-family: var(--sans);
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
    }

    :focus-visible {
      outline: 2px solid var(--primary);
      outline-offset: 2px;
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        transition: none !important;
        animation: none !important;
      }
    }

    .layout {
      display: grid;
      grid-template-columns: 240px minmax(0, 1fr);
      min-height: 100vh;
    }

    .sidebar {
      background: var(--surface);
      border-right: 1px solid var(--border);
      padding: 20px 14px;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 0 6px;
    }

    .brand-icon {
      width: 34px;
      height: 34px;
      border-radius: 9px;
      background: var(--primary);
      color: #fff;
      display: grid;
      place-items: center;
      font-weight: 800;
      font-size: 0.9rem;
      flex-shrink: 0;
    }

    .brand-name { font-weight: 700; font-size: 1rem; }
    .brand-sub { font-size: 0.76rem; color: var(--muted); }

    .nav { display: grid; gap: 4px; }

    .nav-link {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 10px 12px;
      border-radius: 8px;
      text-decoration: none;
      color: var(--muted);
      font-weight: 600;
      font-size: 0.9rem;
    }

    .nav-link:hover { background: var(--surface-soft); color: var(--text); }
    .nav-link.active { background: var(--primary-soft); color: var(--primary); }

    .side-footer {
      margin-top: auto;
      padding: 12px;
      border-radius: 10px;
      background: var(--surface-soft);
      border: 1px solid var(--border);
      display: grid;
      gap: 8px;
      font-size: 0.82rem;
    }

    .main-area { display: flex; flex-direction: column; min-width: 0; }

    .topbar {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 14px 24px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }

    .page-title { font-size: 1.05rem; font-weight: 700; margin: 0; }
    .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }

    .content {
      max-width: 1040px;
      width: 100%;
      margin: 0 auto;
      padding: 22px 24px 40px;
      display: grid;
      gap: 18px;
    }

    button, .btn-link {
      border: 1px solid var(--border-strong);
      background: var(--surface);
      color: var(--text);
      padding: 8px 14px;
      border-radius: 8px;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }

    button:hover:not(:disabled), .btn-link:hover { background: var(--surface-soft); }

    button.primary, .btn-link.primary {
      background: var(--primary);
      border-color: var(--primary);
      color: #fff;
    }

    button.primary:hover:not(:disabled), .btn-link.primary:hover {
      background: var(--primary-hover);
      border-color: var(--primary-hover);
    }

    button.approve { background: var(--ok); border-color: var(--ok); color: #fff; }
    button.approve:hover:not(:disabled) { background: #047857; }

    button.reject { background: var(--surface); border-color: var(--err); color: var(--err); }
    button.reject:hover:not(:disabled) { background: var(--err-soft); }

    button.filter-active {
      background: var(--primary-soft);
      border-color: var(--primary);
      color: var(--primary);
    }

    button:disabled { opacity: 0.5; cursor: not-allowed; }

    input[type="text"] {
      border: 1px solid var(--border-strong);
      background: var(--surface);
      color: var(--text);
      border-radius: 8px;
      padding: 8px 11px;
      font-size: 0.86rem;
      min-width: 210px;
    }

    #banner {
      display: none;
      padding: 12px 16px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-size: 0.9rem;
      font-weight: 500;
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px;
      box-shadow: var(--shadow);
      display: grid;
      gap: 12px;
    }

    .section-head {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }

    h2 { margin: 0; font-size: 1rem; font-weight: 700; }

    .kpi-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
    .kpi-label { font-size: 0.8rem; color: var(--muted); font-weight: 600; }
    .kpi-value { font-size: 1.7rem; font-weight: 700; }
    .kpi-sub { font-size: 0.8rem; color: var(--muted); }

    .stepper { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }

    .step-chip {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
      display: grid;
      gap: 4px;
    }

    .step-chip-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 0.84rem;
      font-weight: 700;
    }

    .badge {
      display: inline-flex;
      align-items: center;
      padding: 2px 9px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      background: var(--surface-soft);
      border: 1px solid var(--border);
      color: var(--muted);
      white-space: nowrap;
    }

    .badge.ok { color: var(--ok); background: var(--ok-soft); border-color: #a7f3d0; }
    .badge.warn { color: var(--warn); background: var(--warn-soft); border-color: #fde68a; }
    .badge.err { color: var(--err); background: var(--err-soft); border-color: #fecaca; }

    .call-to-action {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 14px 18px;
      border-radius: 12px;
      background: var(--warn-soft);
      border: 1px solid #fde68a;
    }

    .health-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
      gap: 10px;
    }

    .health-tile {
      border: 1px solid var(--border);
      background: var(--surface-soft);
      border-radius: 9px;
      padding: 10px 12px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 0.85rem;
    }

    .action-card {
      border: 1px solid var(--border);
      background: var(--surface-soft);
      border-radius: 10px;
      padding: 16px;
      display: grid;
      gap: 10px;
    }

    .action-card.pending { border-color: #fde68a; background: #fffdf5; }

    .row {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }

    .muted { color: var(--muted); font-size: 0.86rem; }
    .mono { font-family: var(--mono); font-size: 0.8rem; word-break: break-word; }

    .ai-box {
      background: var(--primary-soft);
      border: 1px solid #bfdbfe;
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 0.86rem;
      color: #1e3a8a;
    }

    .decision-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      padding-top: 8px;
      border-top: 1px solid var(--border);
    }

    .operator-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      background: var(--surface-soft);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
    }

    .table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 9px; }
    table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
    th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--border); }
    th {
      background: var(--surface-soft);
      font-size: 0.76rem;
      text-transform: uppercase;
      color: var(--muted);
    }
    tr:last-child td { border-bottom: none; }

    details { font-size: 0.82rem; color: var(--muted); }
    summary { cursor: pointer; font-weight: 600; }

    @media (max-width: 900px) {
      .layout { grid-template-columns: 1fr; }
      .sidebar { border-right: none; border-bottom: 1px solid var(--border); }
      .nav { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .kpi-grid { grid-template-columns: 1fr; }
      .stepper { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }

    @media (max-width: 560px) {
      .nav { grid-template-columns: 1fr; }
      .stepper { grid-template-columns: 1fr; }
      .content { padding: 14px; }
      input[type="text"] { min-width: 0; width: 100%; }
    }
  </style>
</head>
<body>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-icon" aria-hidden="true">SI</div>
        <div>
          <div class="brand-name">SentinelIOps</div>
          <div class="brand-sub">Supervised AIOps</div>
        </div>
      </div>
      <nav class="nav" aria-label="Primary navigation">
__NAV_LINKS__
      </nav>
      <div class="side-footer">
        <div class="row">
          <span>Monitoring</span>
          <span id="monitor-badge" class="badge">...</span>
        </div>
        <button id="monitor-btn" onclick="toggleMonitor()">Start auto</button>
      </div>
    </aside>

    <div class="main-area">
      <header class="topbar">
        <h1 id="page-title" class="page-title">SentinelIOps Console</h1>
        <div class="actions">
          <button id="btn-dry" class="primary" onclick="triggerScan('dry_run')">
            Scan (Dry-Run)
          </button>
          <button id="btn-live" onclick="triggerScan('live')">Scan (Live)</button>
          <button onclick="refreshPage()">Refresh</button>
        </div>
      </header>

      <main class="content">
        <div id="banner" role="status" aria-live="polite"></div>
        <div id="page-root">
          <div class="card"><div class="muted">Loading...</div></div>
        </div>
      </main>
    </div>
  </div>

  <script>
    const ACTIVE_PAGE = "__ACTIVE_PAGE__";
    const PAGE_TITLES = {
      overview: "Overview",
      approvals: "Validation & Remediation",
      diagnostics: "Diagnostics & Runbooks",
      history: "Run History"
    };
    const ACTION_LABELS = {
      "docker.container.restart": "Restart container",
      "docker.container.start": "Start stopped container",
      "docker.container.stop": "Stop container",
      "docker.container.pause": "Pause container",
      "docker.container.unpause": "Unpause container",
      "docker.container.scale_resources": "Scale CPU / Memory (capped)"
    };
    const STATUS_LABELS = {
      success: "Success",
      healthy: "Healthy",
      verified: "Verified",
      ready_for_review: "Ready for review",
      dry_run: "Dry-run OK",
      degraded: "Degraded",
      unhealthy: "Unhealthy",
      awaiting_approval: "Awaiting approval",
      approval_rejected: "Rejected",
      succeeded: "Executed",
      failed: "Failed",
      blocked: "Blocked",
      unknown: "Unknown",
      findings: "Findings",
      no_anomalies: "No anomalies",
      partial: "Partial",
      idle: "Idle"
    };

    let monitorRunning = false;
    let approvalFilter = "pending";
    let showRollbacks = false;
    let lastHealth = null;
    let cachedRuns = [];

    function badgeTone(status) {
      const s = String(status || "").toLowerCase();
      if (["success", "healthy", "verified", "ready_for_review", "dry_run",
           "succeeded", "no_anomalies", "available", "ok"].includes(s)) return "ok";
      if (["degraded", "awaiting_approval", "partial", "findings",
           "fallback", "medium", "high"].includes(s)) return "warn";
      if (["failed", "blocked", "unhealthy", "not_verified",
           "approval_rejected", "critical"].includes(s)) return "err";
      return "";
    }

    function labelFor(status) {
      const s = String(status || "");
      return STATUS_LABELS[s.toLowerCase()] || s;
    }

    function el(tag, cls, text) {
      const node = document.createElement(tag);
      if (cls) node.className = cls;
      if (text !== undefined && text !== null) node.textContent = text;
      return node;
    }

    function showBanner(msg, tone) {
      const b = document.getElementById("banner");
      b.textContent = msg;
      b.style.display = "block";
      if (tone === "err") {
        b.style.borderColor = "#fecaca";
        b.style.background = "var(--err-soft)";
        b.style.color = "#991b1b";
      } else if (tone === "warn") {
        b.style.borderColor = "#fde68a";
        b.style.background = "var(--warn-soft)";
        b.style.color = "#92400e";
      } else {
        b.style.borderColor = "#a7f3d0";
        b.style.background = "var(--ok-soft)";
        b.style.color = "#065f46";
      }
    }

    function getSelectedRunId() {
      const params = new URLSearchParams(window.location.search);
      return params.get("run_id");
    }

    function getCurrentRun() {
      const wanted = getSelectedRunId();
      if (wanted) {
        const match = cachedRuns.find((r) => r.run_id === wanted);
        if (match) return match;
      }
      return cachedRuns[0] || null;
    }

    function getSavedOperatorId() {
      return localStorage.getItem("sentinelops_operator_id") || "operator@sentinelops";
    }

    function saveOperatorId(val) {
      if (val && val.trim()) localStorage.setItem("sentinelops_operator_id", val.trim());
    }

    async function apiJson(path, options) {
      const resp = await fetch(path, options);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || resp.statusText || "Server error");
      return data;
    }

    async function toggleMonitor() {
      const action = monitorRunning ? "stop" : "start";
      try {
        const res = await apiJson("/api/v1/monitor/" + action, { method: "POST" });
        monitorRunning = Boolean(res.running);
        showBanner(
          monitorRunning ? "Automatic monitoring started." : "Automatic monitoring stopped.",
          "ok"
        );
        await refreshPage();
      } catch (err) {
        showBanner("Unable to toggle monitor: " + err.message, "err");
      }
    }

    async function triggerScan(mode) {
      const b1 = document.getElementById("btn-dry");
      const b2 = document.getElementById("btn-live");
      b1.disabled = true;
      b2.disabled = true;
      try {
        const modeText = mode === "live" ? "Live" : "Dry-Run";
        showBanner("Running pipeline (" + modeText + ")...", "warn");
        const report = await apiJson("/api/v1/pipeline/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode })
        });
        const url = new URL(window.location.href);
        url.searchParams.set("run_id", report.run_id);
        window.history.replaceState({}, "", url.toString());
        showBanner(
          "Scan completed: " + labelFor(report.status) + " (" +
            report.runbooks.length + " runbook(s)).",
          "ok"
        );
        await refreshPage();
      } catch (err) {
        showBanner("Scan failed: " + err.message, "err");
      } finally {
        b1.disabled = false;
        b2.disabled = false;
      }
    }

    async function submitDecision(runbookId, stepId, outcome, buttonEl) {
      const opInput = document.getElementById("operator-id");
      const operatorId = opInput ? opInput.value.trim() : "";
      if (!operatorId) {
        if (opInput) opInput.focus();
        showBanner("Enter an authorized Operator ID before submitting a decision.", "err");
        return;
      }
      saveOperatorId(operatorId);

      if (outcome === "approved") {
        const ok = window.confirm("Confirm LIVE Docker execution for this step?");
        if (!ok) return;
      }

      const reasonEl = document.getElementById("reason-" + runbookId + "-" + stepId);
      const reason = reasonEl ? reasonEl.value.trim() : "";
      const row = buttonEl.closest(".decision-row");
      const buttons = row ? Array.from(row.querySelectorAll("button")) : [buttonEl];
      for (const b of buttons) b.disabled = true;

      try {
        showBanner("Submitting decision...", "warn");
        const updated = await apiJson("/api/v1/runbooks/" + runbookId + "/decision", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            step_id: stepId,
            outcome: outcome,
            decided_by: operatorId,
            reason: reason || null
          })
        });
        const url = new URL(window.location.href);
        url.searchParams.set("run_id", updated.run_id);
        window.history.replaceState({}, "", url.toString());
        showBanner(
          outcome === "approved"
            ? "Action approved and executed. Status: " + labelFor(updated.status)
            : "Action rejected and recorded.",
          "ok"
        );
        await refreshPage();
      } catch (err) {
        for (const b of buttons) b.disabled = false;
        showBanner("Decision rejected: " + err.message, "err");
      }
    }

    function renderSidebarMonitor(health) {
      monitorRunning = Boolean(health.monitor.running);
      const badge = document.getElementById("monitor-badge");
      badge.textContent = monitorRunning
        ? "Running (" + health.monitor.run_count + ")"
        : "Manual";
      badge.className = "badge " + (monitorRunning ? "ok" : "");
      const btn = document.getElementById("monitor-btn");
      btn.disabled = !health.monitor.configured;
      btn.textContent = monitorRunning ? "Stop auto" : "Start auto";
    }

    function buildStepper(run) {
      const box = el("section", "stepper");
      const a1 = run && run.anomaly_report;
      const a2 = run && run.diagnostic_report;
      const rbs = run && run.runbooks ? run.runbooks : [];
      const a4 = run && run.executor_control_report;

      const steps = [
        [
          "1. Detection",
          a1 ? a1.execution_status : "idle",
          a1 ? a1.anomaly_count + " anomaly(ies)" : "Awaiting scan"
        ],
        [
          "2. Diagnosis",
          a2 ? a2.diagnostic_status : "idle",
          a2 ? a2.hypotheses.length + " hypothesis(es)" : "Awaiting"
        ],
        [
          "3. Runbook",
          rbs.length ? rbs[0].status : (a2 ? "ok" : "idle"),
          rbs.length ? rbs.length + " runbook(s)" : "None required"
        ],
        [
          "4. Remediation",
          a4 ? a4.execution_report.status : "idle",
          a4 && a4.verification_report
            ? "Verify: " + labelFor(a4.verification_report.overall_status)
            : (a4 ? labelFor(a4.execution_report.status) : "Not executed")
        ]
      ];
      for (const [title, st, sub] of steps) {
        const chip = el("div", "step-chip");
        const top = el("div", "step-chip-top");
        top.appendChild(el("span", "", title));
        top.appendChild(el("span", "badge " + badgeTone(st), labelFor(st)));
        chip.appendChild(top);
        chip.appendChild(el("div", "muted", sub));
        box.appendChild(chip);
      }
      return box;
    }

    function extractActionItems(run) {
      const runbooks = run ? run.runbooks : [];
      const execReport = run && run.executor_control_report
        ? run.executor_control_report.execution_report
        : null;
      const execMap = new Map();
      if (execReport) {
        for (const sr of execReport.step_results || []) {
          execMap.set(sr.runbook_id + ":" + sr.step_id, sr);
        }
      }
      const items = [];
      for (const rb of runbooks) {
        for (const step of rb.steps) {
          if (!step.action_ref) continue;
          const sr = execMap.get(rb.runbook_id + ":" + step.step_id) || null;
          const isRollback = step.step_type === "rollback";
          const handled = sr && ["succeeded", "approval_rejected"].includes(sr.status);
          if (isRollback && !showRollbacks && !handled) continue;
          const canDecide =
            rb.status === "ready_for_review" &&
            (!sr || ["awaiting_approval", "dry_run"].includes(sr.status));
          items.push({ rb, step, sr, canDecide });
        }
      }
      return items;
    }

    function renderOverviewPage(root, run, health) {
      root.appendChild(buildStepper(run));

      const items = extractActionItems(run);
      const pendingCount = items.filter((x) => x.canDecide).length;
      if (pendingCount > 0) {
        const cta = el("div", "call-to-action");
        const txt = el("div");
        txt.appendChild(
          el("strong", "", pendingCount + " action(s) waiting for human approval.")
        );
        txt.appendChild(
          el("div", "muted", "Open the Approvals page to approve or reject.")
        );
        const link = el("a", "btn-link primary", "Open Approvals");
        link.href = run ? "/approvals?run_id=" + run.run_id : "/approvals";
        cta.appendChild(txt);
        cta.appendChild(link);
        root.appendChild(cta);
      }

      const kpi = el("div", "kpi-grid");
      const infraComps = health.infrastructure ? health.infrastructure.components || {} : {};
      const comps = Object.values(infraComps);
      const healthyCount = comps.filter((c) => c.status === "healthy").length;
      const anomalies = run && run.anomaly_report ? run.anomaly_report.anomaly_count : 0;
      const anomSub = run ? "Status: " + labelFor(run.status) : "No scan yet";

      const cards = [
        ["Healthy components", healthyCount + " / " + comps.length, "Docker & Prometheus"],
        ["Detected anomalies", String(anomalies), anomSub],
        ["Pending actions", String(pendingCount), "Approval required"]
      ];
      for (const [lbl, val, sub] of cards) {
        const c = el("div", "card");
        c.appendChild(el("div", "kpi-label", lbl));
        c.appendChild(el("div", "kpi-value", val));
        c.appendChild(el("div", "kpi-sub", sub));
        kpi.appendChild(c);
      }
      root.appendChild(kpi);

      const healthCard = el("section", "card");
      const head = el("div", "section-head");
      head.appendChild(el("h2", "", "Infrastructure Health"));
      const infra = health.infrastructure;
      const infraSt = infra ? infra.overall_status : "unavailable";
      head.appendChild(el("span", "badge " + badgeTone(infraSt), labelFor(infraSt)));
      healthCard.appendChild(head);

      const grid = el("div", "health-grid");
      if (!infra) {
        grid.appendChild(el("div", "muted", "Prometheus or Docker is unreachable."));
      } else {
        for (const [name, check] of Object.entries(infra.components || {})) {
          const tile = el("div", "health-tile");
          tile.appendChild(el("span", "mono", name.replace("container:", "")));
          tile.appendChild(el("span", "badge " + badgeTone(check.status), labelFor(check.status)));
          grid.appendChild(tile);
        }
      }
      healthCard.appendChild(grid);
      root.appendChild(healthCard);
    }

    function renderApprovalsPage(root, run) {
      const opBar = el("div", "operator-bar");
      const lbl = el("label", "", "Authorized operator:");
      lbl.setAttribute("for", "operator-id");
      lbl.style.fontWeight = "600";
      lbl.style.fontSize = "0.86rem";
      const opInput = el("input");
      opInput.type = "text";
      opInput.id = "operator-id";
      opInput.value = getSavedOperatorId();
      opInput.placeholder = "e.g. operator@sentinelops";
      opInput.onchange = () => saveOperatorId(opInput.value);
      opBar.appendChild(lbl);
      opBar.appendChild(opInput);
      opBar.appendChild(el("span", "muted", "Saved locally for your approval decisions."));
      root.appendChild(opBar);

      const items = extractActionItems(run);
      const pending = items.filter((x) => x.canDecide);
      const done = items.filter((x) => !x.canDecide);

      const filterCard = el("section", "card");
      const head = el("div", "section-head");
      head.appendChild(el("h2", "", "Human Approval Queue"));
      const filterBtns = el("div", "actions");
      const defs = [
        ["pending", "Pending (" + pending.length + ")"],
        ["done", "Completed (" + done.length + ")"],
        ["all", "All (" + items.length + ")"]
      ];
      for (const [key, label] of defs) {
        const b = el("button", approvalFilter === key ? "filter-active" : "", label);
        b.onclick = () => {
          approvalFilter = key;
          renderPageContent();
        };
        filterBtns.appendChild(b);
      }
      const rbWrap = el("label", "muted");
      rbWrap.style.display = "inline-flex";
      rbWrap.style.alignItems = "center";
      rbWrap.style.gap = "6px";
      const rbCheck = el("input");
      rbCheck.type = "checkbox";
      rbCheck.checked = showRollbacks;
      rbCheck.onchange = () => {
        showRollbacks = rbCheck.checked;
        renderPageContent();
      };
      rbWrap.appendChild(rbCheck);
      rbWrap.appendChild(el("span", "", "Show rollbacks (stop/unpause)"));
      filterBtns.appendChild(rbWrap);
      head.appendChild(filterBtns);
      filterCard.appendChild(head);

      const visible =
        approvalFilter === "pending" ? pending : approvalFilter === "done" ? done : items;

      if (!visible.length) {
        filterCard.appendChild(
          el(
            "div",
            "muted",
            items.length
              ? "No actions match this filter."
              : "No remediation actions proposed yet. Run Scan (Live) above."
          )
        );
      } else {
        for (const { rb, step, sr, canDecide } of visible) {
          const card = el("div", "action-card" + (canDecide ? " pending" : ""));
          const top = el("div", "row");
          const friendly = ACTION_LABELS[step.action_ref] || step.title;
          const targets = (rb.hypothesis.affected_resources || []).join(", ") || "Target";
          top.appendChild(el("strong", "", friendly + " — " + targets));
          const stVal = sr ? sr.status : rb.status;
          top.appendChild(el("span", "badge " + badgeTone(stVal), labelFor(stVal)));
          card.appendChild(top);
          const incText = "Incident: " + rb.hypothesis.title + " (" + rb.hypothesis.code + ")";
          card.appendChild(el("div", "muted", incText));

          const aiExplain = rb.enrichment && rb.enrichment.step_explanations
            ? rb.enrichment.step_explanations.find((x) => x.step_id === step.step_id)
            : null;
          if (aiExplain) {
            card.appendChild(el("div", "ai-box", "AI explanation: " + aiExplain.explanation));
          }
          if (sr && (sr.output_summary || sr.error)) {
            card.appendChild(el("div", "muted", "Result: " + (sr.output_summary || sr.error)));
          }
          if (canDecide) {
            const drow = el("div", "decision-row");
            const reason = el("input");
            reason.type = "text";
            reason.id = "reason-" + rb.runbook_id + "-" + step.step_id;
            reason.placeholder = "Reason (optional)";
            reason.setAttribute("aria-label", "Reason for " + step.step_id);
            const btnOk = el("button", "approve", "Approve & Execute");
            btnOk.onclick = () => submitDecision(rb.runbook_id, step.step_id, "approved", btnOk);
            const btnNo = el("button", "reject", "Reject");
            btnNo.onclick = () => submitDecision(rb.runbook_id, step.step_id, "rejected", btnNo);
            drow.appendChild(reason);
            drow.appendChild(btnOk);
            drow.appendChild(btnNo);
            card.appendChild(drow);
          }

          const det = el("details");
          det.appendChild(el("summary", "", "Technical details"));
          det.appendChild(
            el("div", "mono", "action=" + step.action_ref + " | step=" + step.step_id)
          );
          if (sr && sr.intent_fingerprint) {
            det.appendChild(el("div", "mono", "fingerprint=" + sr.intent_fingerprint));
          }
          card.appendChild(det);
          filterCard.appendChild(card);
        }
      }

      const verif = run && run.executor_control_report
        ? run.executor_control_report.verification_report
        : null;
      if (verif) {
        filterCard.appendChild(
          el("div", "muted", "Post-execution verification: " + labelFor(verif.overall_status))
        );
      }
      root.appendChild(filterCard);
    }

    function renderDiagnosticsPage(root, run) {
      const anomCard = el("section", "card");
      const aHead = el("div", "section-head");
      const anomalies = run && run.anomaly_report ? run.anomaly_report.anomalies : [];
      aHead.appendChild(el("h2", "", "Detected Anomalies"));
      const anomTone = "badge " + (anomalies.length ? "warn" : "ok");
      aHead.appendChild(el("span", anomTone, String(anomalies.length)));
      anomCard.appendChild(aHead);
      if (!anomalies.length) {
        anomCard.appendChild(el("div", "muted", "No metric anomalies in this run."));
      } else {
        const wrap = el("div", "table-wrap");
        const table = el("table");
        const thead = el("thead");
        const hr = el("tr");
        for (const h of ["Severity", "Resource", "Metric", "Value", "Method"]) {
          hr.appendChild(el("th", "", h));
        }
        thead.appendChild(hr);
        table.appendChild(thead);
        const tbody = el("tbody");
        for (const a of anomalies) {
          const tr = el("tr");
          const tdSev = el("td");
          tdSev.appendChild(el("span", "badge " + badgeTone(a.severity), a.severity));
          tr.appendChild(tdSev);
          tr.appendChild(el("td", "mono", a.resource_name));
          tr.appendChild(el("td", "mono", a.metric_name));
          tr.appendChild(el("td", "mono", Number(a.observed_value).toFixed(3)));
          tr.appendChild(el("td", "", a.detection_method));
          tbody.appendChild(tr);
        }
        table.appendChild(tbody);
        wrap.appendChild(table);
        anomCard.appendChild(wrap);
      }
      root.appendChild(anomCard);

      const diagCard = el("section", "card");
      const dHead = el("div", "section-head");
      const diag = run ? run.diagnostic_report : null;
      const dSt = diag ? diag.diagnostic_status : "idle";
      dHead.appendChild(el("h2", "", "Diagnostics & Ollama Summary"));
      dHead.appendChild(el("span", "badge " + badgeTone(dSt), labelFor(dSt)));
      diagCard.appendChild(dHead);
      if (!diag || !diag.hypotheses.length) {
        diagCard.appendChild(el("div", "muted", "No diagnostic hypotheses recorded."));
      } else {
        if (diag.enrichment && diag.enrichment.summary) {
          diagCard.appendChild(el("div", "ai-box", "Ollama summary: " + diag.enrichment.summary));
        }
        if (diag.enrichment && diag.enrichment.root_cause_analysis) {
          diagCard.appendChild(
            el("div", "ai-box", "Root cause analysis: " + diag.enrichment.root_cause_analysis)
          );
        }
        const corr = (diag.enrichment && diag.enrichment.evidence_correlations) || [];
        if (corr.length) {
          const cBox = el("div", "action-card");
          cBox.appendChild(el("strong", "", "Evidence correlations"));
          for (const line of corr) {
            cBox.appendChild(el("div", "muted", "• " + line));
          }
          diagCard.appendChild(cBox);
        }
        const extraChecks = (diag.enrichment && diag.enrichment.additional_checks) || [];
        if (extraChecks.length) {
          const kBox = el("div", "action-card");
          kBox.appendChild(el("strong", "", "Additional checks"));
          for (const line of extraChecks) {
            kBox.appendChild(el("div", "muted", "• " + line));
          }
          diagCard.appendChild(kBox);
        }
        const expMap = new Map(
          ((diag.enrichment && diag.enrichment.hypothesis_explanations) || [])
            .map((x) => [x.hypothesis_id, x.explanation])
        );
        for (const h of diag.hypotheses) {
          const item = el("div", "action-card");
          const top = el("div", "row");
          const targets = (h.affected_resources || []).join(", ");
          top.appendChild(el("strong", "", h.title + " (" + targets + ")"));
          top.appendChild(
            el("span", "badge " + badgeTone(h.confidence), "Confidence: " + h.confidence)
          );
          item.appendChild(top);
          item.appendChild(el("div", "muted", h.summary));
          if (expMap.get(h.hypothesis_id)) {
            item.appendChild(el("div", "ai-box", "Ollama: " + expMap.get(h.hypothesis_id)));
          }
          diagCard.appendChild(item);
        }
      }
      root.appendChild(diagCard);

      const rbCard = el("section", "card");
      const rHead = el("div", "section-head");
      const runbooks = run ? run.runbooks : [];
      rHead.appendChild(el("h2", "", "Runbook Details"));
      rHead.appendChild(el("span", "badge", String(runbooks.length)));
      rbCard.appendChild(rHead);
      if (!runbooks.length) {
        rbCard.appendChild(el("div", "muted", "No runbooks generated."));
      } else {
        for (const rb of runbooks) {
          const item = el("div", "action-card");
          const top = el("div", "row");
          const rbTargets = (rb.hypothesis.affected_resources || []).join(", ");
          top.appendChild(el("strong", "", rb.hypothesis.code + " — " + rbTargets));
          top.appendChild(el("span", "badge " + badgeTone(rb.status), labelFor(rb.status)));
          item.appendChild(top);
          for (const st of rb.steps) {
            item.appendChild(
              el("div", "muted", "• [" + st.step_type + "] " + st.title + " — " + st.description)
            );
          }
          rbCard.appendChild(item);
        }
      }
      root.appendChild(rbCard);
    }

    function renderHistoryPage(root) {
      const card = el("section", "card");
      const head = el("div", "section-head");
      head.appendChild(el("h2", "", "Persisted Runs"));
      head.appendChild(el("span", "badge", String(cachedRuns.length)));
      card.appendChild(head);

      if (!cachedRuns.length) {
        card.appendChild(el("div", "muted", "No runs recorded yet."));
      } else {
        const wrap = el("div", "table-wrap");
        const table = el("table");
        const thead = el("thead");
        const hr = el("tr");
        for (const col of ["Timestamp", "Status", "Anomalies", "Runbooks", "Action"]) {
          hr.appendChild(el("th", "", col));
        }
        thead.appendChild(hr);
        table.appendChild(thead);
        const tbody = el("tbody");
        for (const r of cachedRuns) {
          const tr = el("tr");
          const d = new Date(r.started_at);
          const dateText = Number.isNaN(d.getTime()) ? r.started_at : d.toLocaleString();
          tr.appendChild(el("td", "", dateText));
          const tdSt = el("td");
          tdSt.appendChild(el("span", "badge " + badgeTone(r.status), labelFor(r.status)));
          tr.appendChild(tdSt);
          const rAnom = String(r.anomaly_report ? r.anomaly_report.anomaly_count : 0);
          tr.appendChild(el("td", "", rAnom));
          tr.appendChild(el("td", "", String(r.runbooks.length)));
          const tdAct = el("td");
          const link = el("a", "btn-link", "View");
          link.href = "/?run_id=" + r.run_id;
          tdAct.appendChild(link);
          tr.appendChild(tdAct);
          tbody.appendChild(tr);
        }
        table.appendChild(tbody);
        wrap.appendChild(table);
        card.appendChild(wrap);
      }
      root.appendChild(card);
    }

    function renderPageContent() {
      document.getElementById("page-title").textContent =
        PAGE_TITLES[ACTIVE_PAGE] || "SentinelIOps Console";
      if (lastHealth) renderSidebarMonitor(lastHealth);
      const root = document.getElementById("page-root");
      root.replaceChildren();
      const run = getCurrentRun();

      if (ACTIVE_PAGE === "approvals") renderApprovalsPage(root, run);
      else if (ACTIVE_PAGE === "diagnostics") renderDiagnosticsPage(root, run);
      else if (ACTIVE_PAGE === "history") renderHistoryPage(root);
      else renderOverviewPage(root, run, lastHealth || { infrastructure: null });
    }

    async function refreshPage() {
      try {
        const [health, runs] = await Promise.all([
          apiJson("/health"),
          apiJson("/api/v1/pipelines?limit=15")
        ]);
        lastHealth = health;
        cachedRuns = runs;
        renderPageContent();
      } catch (err) {
        showBanner("Refresh failed: " + err.message, "err");
      }
    }

    refreshPage();
  </script>
</body>
</html>
"""
