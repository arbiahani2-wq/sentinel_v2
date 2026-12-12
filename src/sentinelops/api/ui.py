"""Multi-page, structured operator web UI for SentinelIOps."""

from typing import Literal

PageName = Literal["overview", "approvals", "diagnostics", "history"]

_NAV_ICONS: dict[PageName, str] = {
    "overview": (
        '<svg viewBox="0 0 24 24" aria-hidden="true">'
        '<rect x="3" y="3" width="7" height="9" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="5" rx="1.5"/>'
        '<rect x="14" y="12" width="7" height="9" rx="1.5"/>'
        '<rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>'
    ),
    "approvals": (
        '<svg viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M9 12l2 2 4-4"/>'
        '<path d="M12 3l7 4v5c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V7l7-4z"/></svg>'
    ),
    "diagnostics": (
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>'
    ),
    "history": (
        '<svg viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/>'
        '<path d="M3 3v5h5"/><path d="M12 7v5l3 2"/></svg>'
    ),
}

_NAV_ITEMS: tuple[tuple[PageName, str, str], ...] = (
    ("overview", "/", "Overview"),
    ("approvals", "/approvals", "Approvals"),
    ("diagnostics", "/diagnostics", "Diagnostics & Runbooks"),
    ("history", "/history", "History"),
)


def render_page(active_page: PageName = "overview") -> str:
    """Render one focused page of the SentinelIOps operator console."""

    pending_badge = '<span id="nav-pending-badge" class="nav-count" hidden>0</span>'
    nav_links = "\n".join(
        f'      <a class="nav-link{" active" if key == active_page else ""}" '
        f'data-nav="{key}" href="{href}"'
        f"{' aria-current="page"' if key == active_page else ''}>"
        f'<span class="nav-label">{_NAV_ICONS[key]}<span>{label}</span></span>'
        f"{pending_badge if key == 'approvals' else ''}"
        f"</a>"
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
      --bg: #f3f5f8;
      --surface: #ffffff;
      --surface-soft: #f8fafc;
      --surface-hover: #f1f5f9;
      --border: #e2e8f0;
      --border-strong: #cbd5e1;
      --text: #0f172a;
      --text-secondary: #334155;
      --muted: #64748b;
      --primary: #2563eb;
      --primary-hover: #1d4ed8;
      --primary-soft: #eff6ff;
      --primary-border: #bfdbfe;
      --ok: #059669;
      --ok-text: #065f46;
      --ok-soft: #ecfdf5;
      --ok-border: #a7f3d0;
      --warn: #d97706;
      --warn-text: #92400e;
      --warn-soft: #fffbeb;
      --warn-border: #fde68a;
      --err: #dc2626;
      --err-text: #991b1b;
      --err-soft: #fef2f2;
      --err-border: #fecaca;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
      --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      --radius: 12px;
      --radius-sm: 8px;
      --shadow-xs: 0 1px 2px rgba(15, 23, 42, 0.04);
      --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      font-family: var(--sans);
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
      -webkit-font-smoothing: antialiased;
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
      grid-template-columns: 256px minmax(0, 1fr);
      min-height: 100vh;
    }

    .sidebar {
      position: sticky;
      top: 0;
      height: 100vh;
      background: var(--surface);
      border-right: 1px solid var(--border);
      padding: 20px 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 22px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 11px;
      padding: 0 6px;
      text-decoration: none;
      color: inherit;
    }

    .brand-icon {
      width: 36px;
      height: 36px;
      border-radius: 10px;
      background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
      color: #fff;
      display: grid;
      place-items: center;
      font-weight: 800;
      font-size: 0.88rem;
      letter-spacing: -0.02em;
      flex-shrink: 0;
      box-shadow: 0 2px 6px rgba(37, 99, 235, 0.28);
    }

    .brand-name { font-weight: 700; font-size: 0.98rem; letter-spacing: -0.01em; }
    .brand-sub { font-size: 0.74rem; color: var(--muted); }

    .nav-section-label {
      padding: 0 10px 6px;
      font-size: 0.7rem;
      font-weight: 700;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--muted);
    }

    .nav { display: grid; gap: 3px; }

    .nav-link {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 9px 11px;
      border-radius: var(--radius-sm);
      text-decoration: none;
      color: var(--text-secondary);
      font-weight: 500;
      font-size: 0.88rem;
      transition: background 0.14s ease, color 0.14s ease;
    }

    .nav-label { display: inline-flex; align-items: center; gap: 9px; min-width: 0; }
    .nav-label svg {
      width: 17px;
      height: 17px;
      stroke: currentColor;
      fill: none;
      stroke-width: 1.85;
      stroke-linecap: round;
      stroke-linejoin: round;
      flex-shrink: 0;
      opacity: 0.85;
    }

    .nav-link:hover { background: var(--surface-hover); color: var(--text); }
    .nav-link.active {
      background: var(--primary-soft);
      color: var(--primary);
      font-weight: 600;
    }
    .nav-link.active svg { opacity: 1; }

    .nav-count {
      background: var(--warn-soft);
      color: var(--warn-text);
      border: 1px solid var(--warn-border);
      border-radius: 999px;
      padding: 1px 7px;
      font-size: 0.72rem;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }

    .side-footer {
      margin-top: auto;
      padding: 12px;
      border-radius: 10px;
      background: var(--surface-soft);
      border: 1px solid var(--border);
      display: grid;
      gap: 9px;
      font-size: 0.82rem;
    }

    .side-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      color: var(--muted);
      font-size: 0.75rem;
    }

    .main-area { display: flex; flex-direction: column; min-width: 0; }

    .topbar {
      position: sticky;
      top: 0;
      z-index: 10;
      background: rgba(255, 255, 255, 0.92);
      backdrop-filter: blur(8px);
      border-bottom: 1px solid var(--border);
      padding: 13px 28px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }

    .title-group { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    .page-title {
      font-size: 1.08rem;
      font-weight: 700;
      margin: 0;
      letter-spacing: -0.015em;
    }

    .run-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 3px 10px;
      border-radius: 999px;
      background: var(--surface-soft);
      border: 1px solid var(--border);
      color: var(--muted);
      font-size: 0.76rem;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
    }

    .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }

    .content {
      max-width: 1120px;
      width: 100%;
      margin: 0 auto;
      padding: 22px 28px 48px;
      display: grid;
      gap: 18px;
    }

    #page-root { display: grid; gap: 18px; }

    button, .btn-link {
      border: 1px solid var(--border-strong);
      background: var(--surface);
      color: var(--text);
      padding: 8px 13px;
      border-radius: var(--radius-sm);
      font-size: 0.84rem;
      font-weight: 600;
      font-family: inherit;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: background 0.14s ease, border-color 0.14s ease, color 0.14s ease;
      box-shadow: var(--shadow-xs);
    }

    button:hover:not(:disabled), .btn-link:hover {
      background: var(--surface-hover);
      border-color: #94a3b8;
    }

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
    button.approve:hover:not(:disabled) { background: #047857; border-color: #047857; }

    button.reject {
      background: var(--surface);
      border-color: var(--err-border);
      color: var(--err);
    }
    button.reject:hover:not(:disabled) {
      background: var(--err-soft);
      border-color: var(--err);
    }

    button.ghost {
      border-color: transparent;
      background: transparent;
      box-shadow: none;
      color: var(--muted);
      padding: 4px 8px;
    }
    button.ghost:hover:not(:disabled) { background: rgba(15, 23, 42, 0.06); color: var(--text); }

    button.filter-active {
      background: var(--primary-soft);
      border-color: var(--primary);
      color: var(--primary);
    }

    button:disabled { opacity: 0.55; cursor: not-allowed; }

    input[type="text"] {
      border: 1px solid var(--border-strong);
      background: var(--surface);
      color: var(--text);
      border-radius: var(--radius-sm);
      padding: 8px 11px;
      font-size: 0.85rem;
      font-family: inherit;
      min-width: 220px;
      transition: border-color 0.14s ease, box-shadow 0.14s ease;
    }

    input[type="text"]:focus {
      outline: none;
      border-color: var(--primary);
      box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14);
    }

    input[type="checkbox"] {
      width: 15px;
      height: 15px;
      accent-color: var(--primary);
      cursor: pointer;
    }

    #banner {
      display: none;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 11px 14px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-size: 0.87rem;
      font-weight: 500;
      box-shadow: var(--shadow-xs);
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow-sm);
      display: grid;
      gap: 13px;
    }

    .section-head {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }

    h2 { margin: 0; font-size: 0.98rem; font-weight: 700; letter-spacing: -0.01em; }
    h3 { margin: 0; font-size: 0.9rem; font-weight: 700; color: var(--text); }

    .kpi-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
    .kpi-card { gap: 6px; padding: 16px 18px; }
    .kpi-label { font-size: 0.78rem; color: var(--muted); font-weight: 600; }
    .kpi-value {
      font-size: 1.75rem;
      font-weight: 750;
      letter-spacing: -0.025em;
      font-variant-numeric: tabular-nums;
      line-height: 1.15;
    }
    .kpi-value.warn { color: var(--warn-text); }
    .kpi-value.ok { color: var(--ok-text); }
    .kpi-sub { font-size: 0.79rem; color: var(--muted); }

    .stepper { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }

    .step-chip {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 13px 14px;
      display: grid;
      gap: 5px;
      text-decoration: none;
      color: inherit;
      box-shadow: var(--shadow-xs);
      transition: border-color 0.14s ease, transform 0.14s ease, box-shadow 0.14s ease;
    }

    .step-chip:hover {
      border-color: var(--primary-border);
      box-shadow: var(--shadow-sm);
      transform: translateY(-1px);
    }

    .step-chip-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 0.83rem;
      font-weight: 700;
    }

    .badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 2px 9px;
      border-radius: 999px;
      font-size: 0.73rem;
      font-weight: 650;
      background: var(--surface-soft);
      border: 1px solid var(--border);
      color: var(--text-secondary);
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }

    .badge::before {
      content: "";
      width: 6px;
      height: 6px;
      border-radius: 999px;
      background: #94a3b8;
      flex-shrink: 0;
    }

    .badge.ok { color: var(--ok-text); background: var(--ok-soft); border-color: var(--ok-border); }
    .badge.ok::before { background: var(--ok); }
    .badge.warn {
      color: var(--warn-text);
      background: var(--warn-soft);
      border-color: var(--warn-border);
    }
    .badge.warn::before { background: var(--warn); }
    .badge.err {
      color: var(--err-text);
      background: var(--err-soft);
      border-color: var(--err-border);
    }
    .badge.err::before { background: var(--err); }
    .badge.no-dot::before { display: none; }

    @keyframes pulse {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.35; }
    }
    .badge.live-dot::before { animation: pulse 1.8s ease-in-out infinite; }

    .call-to-action {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 15px 18px;
      border-radius: var(--radius);
      background: linear-gradient(90deg, #fffbeb 0%, #fef3c7 100%);
      border: 1px solid var(--warn-border);
      box-shadow: var(--shadow-xs);
    }

    .health-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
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
      font-size: 0.84rem;
    }

    .health-tile.unhealthy { border-color: var(--err-border); background: var(--err-soft); }
    .health-tile.degraded { border-color: var(--warn-border); background: var(--warn-soft); }

    .group-block {
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 14px;
      background: var(--surface-soft);
      display: grid;
      gap: 11px;
    }

    .group-head {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding-bottom: 8px;
      border-bottom: 1px solid var(--border);
    }

    .action-card {
      border: 1px solid var(--border);
      background: var(--surface);
      border-radius: 10px;
      padding: 14px 16px;
      display: grid;
      gap: 9px;
    }

    .action-card.pending {
      border-color: var(--warn-border);
      border-left: 3px solid var(--warn);
      background: #fffefa;
    }

    .row {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }

    .chip-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }

    .muted { color: var(--muted); font-size: 0.84rem; }
    .mono { font-family: var(--mono); font-size: 0.79rem; word-break: break-word; }

    .ai-box {
      background: var(--primary-soft);
      border: 1px solid var(--primary-border);
      border-left: 3px solid var(--primary);
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 0.85rem;
      color: #1e3a8a;
    }

    .ai-box.rca {
      background: #f5f3ff;
      border-color: #ddd6fe;
      border-left-color: #7c3aed;
      color: #4c1d95;
    }

    .bullet-list {
      margin: 4px 0 0;
      padding-left: 18px;
      color: var(--text-secondary);
      font-size: 0.84rem;
      display: grid;
      gap: 3px;
    }

    .decision-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      padding-top: 10px;
      border-top: 1px solid var(--border);
    }

    .operator-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      justify-content: space-between;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px 16px;
      box-shadow: var(--shadow-xs);
    }

    .empty-state {
      border: 1px dashed var(--border-strong);
      border-radius: 10px;
      padding: 28px 18px;
      text-align: center;
      display: grid;
      justify-items: center;
      gap: 8px;
      color: var(--muted);
      background: var(--surface-soft);
    }

    .empty-state strong { color: var(--text); font-size: 0.94rem; }

    .table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.84rem;
      font-variant-numeric: tabular-nums;
    }
    th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--border); }
    th {
      background: var(--surface-soft);
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--muted);
    }
    tbody tr:hover { background: var(--surface-soft); }
    tr:last-child td { border-bottom: none; }

    .link-group { display: flex; flex-wrap: wrap; gap: 6px; }
    .btn-sm { padding: 5px 10px; font-size: 0.78rem; }

    details { font-size: 0.81rem; color: var(--muted); }
    summary { cursor: pointer; font-weight: 600; user-select: none; }
    details[open] summary { margin-bottom: 6px; }

    @media (max-width: 960px) {
      .layout { grid-template-columns: 1fr; }
      .sidebar {
        position: static;
        height: auto;
        border-right: none;
        border-bottom: 1px solid var(--border);
        gap: 14px;
      }
      .nav { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .nav-section-label { display: none; }
      .kpi-grid { grid-template-columns: 1fr; }
      .stepper { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .topbar { padding: 12px 16px; }
      .content { padding: 16px; }
    }

    @media (max-width: 560px) {
      .nav { grid-template-columns: 1fr; }
      .stepper { grid-template-columns: 1fr; }
      input[type="text"] { min-width: 0; width: 100%; }
      .decision-row button { flex: 1; }
    }
  </style>
</head>
<body>
  <div class="layout">
    <aside class="sidebar">
      <a class="brand" href="/">
        <div class="brand-icon" aria-hidden="true">SI</div>
        <div>
          <div class="brand-name">SentinelIOps</div>
          <div class="brand-sub">Supervised AIOps</div>
        </div>
      </a>
      <div>
        <div class="nav-section-label">Console</div>
        <nav class="nav" aria-label="Primary navigation">
__NAV_LINKS__
        </nav>
      </div>
      <div class="side-footer">
        <div class="row">
          <span style="font-weight:600;">Monitoring</span>
          <span id="monitor-badge" class="badge">...</span>
        </div>
        <button id="monitor-btn" onclick="toggleMonitor()">Start auto</button>
        <div class="side-meta">
          <span>Updated</span>
          <span id="last-updated">—</span>
        </div>
      </div>
    </aside>

    <div class="main-area">
      <header class="topbar">
        <div class="title-group">
          <h1 id="page-title" class="page-title">SentinelIOps Console</h1>
          <span id="run-context-pill" class="run-pill" hidden></span>
        </div>
        <div class="actions">
          <button id="btn-dry" class="primary" onclick="triggerScan('dry_run')">
            Scan (Dry-Run)
          </button>
          <button id="btn-live" onclick="triggerScan('live')">Scan (Live)</button>
          <button onclick="refreshPage()">Refresh</button>
        </div>
      </header>

      <main class="content">
        <div id="banner" role="status" aria-live="polite">
          <span id="banner-text"></span>
          <button class="ghost btn-sm" onclick="hideBanner()" aria-label="Dismiss">&times;</button>
        </div>
        <div id="page-root">
          <div class="card"><div class="muted">Loading console data...</div></div>
        </div>
      </main>
    </div>
  </div>

  <script>
    const ACTIVE_PAGE = "__ACTIVE_PAGE__";
    const PAGE_TITLES = {
      overview: "Overview",
      approvals: "Approvals & Remediation",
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

    function formatTime(iso) {
      const d = new Date(iso);
      return Number.isNaN(d.getTime()) ? String(iso || "—") : d.toLocaleString();
    }

    function relativeTime(iso) {
      const ms = Date.now() - new Date(iso).getTime();
      if (Number.isNaN(ms)) return "";
      const sec = Math.max(0, Math.floor(ms / 1000));
      if (sec < 60) return sec + "s ago";
      const min = Math.floor(sec / 60);
      if (min < 60) return min + "m ago";
      const hr = Math.floor(min / 60);
      if (hr < 24) return hr + "h ago";
      return Math.floor(hr / 24) + "d ago";
    }

    function showBanner(msg, tone) {
      const b = document.getElementById("banner");
      document.getElementById("banner-text").textContent = msg;
      b.style.display = "flex";
      if (tone === "err") {
        b.style.borderColor = "var(--err-border)";
        b.style.background = "var(--err-soft)";
        b.style.color = "var(--err-text)";
      } else if (tone === "warn") {
        b.style.borderColor = "var(--warn-border)";
        b.style.background = "var(--warn-soft)";
        b.style.color = "var(--warn-text)";
      } else {
        b.style.borderColor = "var(--ok-border)";
        b.style.background = "var(--ok-soft)";
        b.style.color = "var(--ok-text)";
      }
    }

    function hideBanner() {
      document.getElementById("banner").style.display = "none";
    }

    function getSelectedRunId() {
      return new URLSearchParams(window.location.search).get("run_id");
    }

    function withRunId(path, run) {
      return run ? path + "?run_id=" + encodeURIComponent(run.run_id) : path;
    }

    function syncNavLinks(run) {
      document.querySelectorAll("a.nav-link[data-nav]").forEach((a) => {
        const base = a.getAttribute("href").split("?")[0];
        a.setAttribute("href", withRunId(base, run));
      });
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
      badge.className = "badge " + (monitorRunning ? "ok live-dot" : "");
      const btn = document.getElementById("monitor-btn");
      btn.disabled = !health.monitor.configured;
      btn.textContent = monitorRunning ? "Stop auto" : "Start auto";
    }

    function updateNavPendingCount(count) {
      const elCount = document.getElementById("nav-pending-badge");
      if (!elCount) return;
      elCount.textContent = String(count);
      elCount.hidden = count <= 0;
    }

    function updateRunPill(run) {
      const pill = document.getElementById("run-context-pill");
      if (!run) {
        pill.hidden = true;
        return;
      }
      const isLatest = cachedRuns.length && cachedRuns[0].run_id === run.run_id;
      const prefix = isLatest ? "Latest run" : "Historical run";
      const rel = relativeTime(run.started_at);
      pill.textContent = prefix + (rel ? " · " + rel : "") + " · " + labelFor(run.status);
      pill.title = "Run ID: " + run.run_id + " (" + formatTime(run.started_at) + ")";
      pill.hidden = false;
    }

    function buildEmptyState(title, body, btnText, btnAction) {
      const box = el("div", "empty-state");
      box.appendChild(el("strong", "", title));
      box.appendChild(el("div", "muted", body));
      if (btnText && btnAction) {
        const b = el("button", "primary btn-sm", btnText);
        b.onclick = btnAction;
        box.appendChild(b);
      }
      return box;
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
          a1 ? a1.anomaly_count + " anomaly(ies)" : "Awaiting scan",
          withRunId("/diagnostics", run)
        ],
        [
          "2. Diagnosis",
          a2 ? a2.diagnostic_status : "idle",
          a2 ? a2.hypotheses.length + " hypothesis(es)" : "Awaiting",
          withRunId("/diagnostics", run)
        ],
        [
          "3. Runbook",
          rbs.length ? rbs[0].status : (a2 ? "ok" : "idle"),
          rbs.length ? rbs.length + " runbook(s)" : "None required",
          withRunId("/approvals", run)
        ],
        [
          "4. Remediation",
          a4 ? a4.execution_report.status : "idle",
          a4 && a4.verification_report
            ? "Verify: " + labelFor(a4.verification_report.overall_status)
            : (a4 ? labelFor(a4.execution_report.status) : "Not executed"),
          withRunId("/approvals", run)
        ]
      ];
      for (const [title, st, sub, href] of steps) {
        const chip = el("a", "step-chip");
        chip.href = href;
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
          el("strong", "", pendingCount + " action(s) waiting for human approval")
        );
        txt.appendChild(
          el("div", "muted", "Review proposed Docker actions before any live execution.")
        );
        const link = el("a", "btn-link primary", "Review Approvals");
        link.href = withRunId("/approvals", run);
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
        [
          "Healthy components",
          healthyCount + " / " + comps.length,
          "Docker & Prometheus",
          comps.length && healthyCount === comps.length ? "ok" : ""
        ],
        [
          "Detected anomalies",
          String(anomalies),
          anomSub,
          anomalies > 0 ? "warn" : ""
        ],
        [
          "Pending actions",
          String(pendingCount),
          pendingCount > 0 ? "Human approval required" : "Queue clear",
          pendingCount > 0 ? "warn" : "ok"
        ]
      ];
      for (const [lbl, val, sub, valTone] of cards) {
        const c = el("div", "card kpi-card");
        c.appendChild(el("div", "kpi-label", lbl));
        c.appendChild(el("div", "kpi-value" + (valTone ? " " + valTone : ""), val));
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
        healthCard.appendChild(
          buildEmptyState(
            "Infrastructure unreachable",
            "Verify Prometheus and Docker Desktop are running, then refresh.",
            "Retry",
            refreshPage
          )
        );
      } else {
        const rank = { unhealthy: 0, degraded: 1, unknown: 2, healthy: 3 };
        const entries = Object.entries(infra.components || {}).sort(
          (a, b) => (rank[a[1].status] ?? 9) - (rank[b[1].status] ?? 9)
        );
        for (const [name, check] of entries) {
          const tileCls =
            check.status === "unhealthy"
              ? "health-tile unhealthy"
              : check.status === "degraded"
                ? "health-tile degraded"
                : "health-tile";
          const tile = el("div", tileCls);
          tile.title = check.message || "";
          tile.appendChild(el("span", "mono", name.replace("container:", "")));
          tile.appendChild(el("span", "badge " + badgeTone(check.status), labelFor(check.status)));
          grid.appendChild(tile);
        }
        healthCard.appendChild(grid);
      }
      root.appendChild(healthCard);
    }

    function renderApprovalsPage(root, run) {
      const opBar = el("div", "operator-bar");
      const left = el("div", "actions");
      const lbl = el("label", "", "Authorized operator");
      lbl.setAttribute("for", "operator-id");
      lbl.style.fontWeight = "600";
      lbl.style.fontSize = "0.85rem";
      const opInput = el("input");
      opInput.type = "text";
      opInput.id = "operator-id";
      opInput.value = getSavedOperatorId();
      opInput.placeholder = "e.g. operator@sentinelops";
      opInput.onchange = () => saveOperatorId(opInput.value);
      left.appendChild(lbl);
      left.appendChild(opInput);
      opBar.appendChild(left);
      opBar.appendChild(
        el("span", "muted", "Stored locally and recorded with each approval decision.")
      );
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
        const b = el("button", "btn-sm" + (approvalFilter === key ? " filter-active" : ""), label);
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
      rbWrap.style.marginLeft = "4px";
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
          items.length
            ? buildEmptyState(
                "No actions match this filter",
                "Switch to All or Completed to inspect other remediation steps."
              )
            : buildEmptyState(
                "No remediation actions proposed",
                "Run a Live or Dry-Run scan to analyze infrastructure health.",
                "Run Dry-Run Scan",
                () => triggerScan("dry_run")
              )
        );
      } else {
        const grouped = new Map();
        for (const item of visible) {
          const targets = (item.rb.hypothesis.affected_resources || []).join(", ") || "Target";
          if (!grouped.has(targets)) grouped.set(targets, []);
          grouped.get(targets).push(item);
        }

        for (const [target, groupItems] of grouped.entries()) {
          const group = el("div", "group-block");
          const gHead = el("div", "group-head");
          gHead.appendChild(el("span", "mono", target));
          const gPending = groupItems.filter((x) => x.canDecide).length;
          const gLabel = gPending ? gPending + " pending" : groupItems.length + " item(s)";
          gHead.appendChild(
            el("span", "badge no-dot" + (gPending ? " warn" : ""), gLabel)
          );
          group.appendChild(gHead);

          for (const { rb, step, sr, canDecide } of groupItems) {
            const card = el("div", "action-card" + (canDecide ? " pending" : ""));
            const top = el("div", "row");
            const friendly = ACTION_LABELS[step.action_ref] || step.title;
            top.appendChild(el("strong", "", friendly));
            const chips = el("div", "chip-row");
            if (step.step_type === "rollback") {
              chips.appendChild(el("span", "badge no-dot", "Rollback"));
            }
            const stVal = sr ? sr.status : rb.status;
            chips.appendChild(el("span", "badge " + badgeTone(stVal), labelFor(stVal)));
            top.appendChild(chips);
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
              reason.placeholder = "Decision reason (optional)";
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
            group.appendChild(card);
          }
          filterCard.appendChild(group);
        }
      }

      const verif = run && run.executor_control_report
        ? run.executor_control_report.verification_report
        : null;
      if (verif) {
        const vRow = el("div", "row");
        vRow.appendChild(el("span", "muted", "Post-execution verification"));
        vRow.appendChild(
          el("span", "badge " + badgeTone(verif.overall_status), labelFor(verif.overall_status))
        );
        filterCard.appendChild(vRow);
      }
      root.appendChild(filterCard);
    }

    function renderDiagnosticsPage(root, run) {
      const anomCard = el("section", "card");
      const aHead = el("div", "section-head");
      const anomalies = run && run.anomaly_report ? run.anomaly_report.anomalies : [];
      aHead.appendChild(el("h2", "", "Detected Anomalies"));
      const anomTone = "badge no-dot " + (anomalies.length ? "warn" : "ok");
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
      dHead.appendChild(el("h2", "", "Diagnostics & Root Cause Analysis"));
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
            el("div", "ai-box rca", "Root cause analysis: " + diag.enrichment.root_cause_analysis)
          );
        }
        const corr = (diag.enrichment && diag.enrichment.evidence_correlations) || [];
        if (corr.length) {
          const cBox = el("div", "action-card");
          cBox.appendChild(el("h3", "", "Evidence correlations"));
          const ul = el("ul", "bullet-list");
          for (const line of corr) ul.appendChild(el("li", "", line));
          cBox.appendChild(ul);
          diagCard.appendChild(cBox);
        }
        const extraChecks = (diag.enrichment && diag.enrichment.additional_checks) || [];
        if (extraChecks.length) {
          const kBox = el("div", "action-card");
          kBox.appendChild(el("h3", "", "Additional checks"));
          const ul = el("ul", "bullet-list");
          for (const line of extraChecks) ul.appendChild(el("li", "", line));
          kBox.appendChild(ul);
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
          if (h.evidence && h.evidence.length) {
            const det = el("details");
            det.appendChild(el("summary", "", "Evidence (" + h.evidence.length + ")"));
            const ul = el("ul", "bullet-list");
            for (const ev of h.evidence) {
              ul.appendChild(el("li", "", "[" + ev.source + "] " + ev.description));
            }
            det.appendChild(ul);
            item.appendChild(det);
          }
          diagCard.appendChild(item);
        }
      }
      root.appendChild(diagCard);

      const rbCard = el("section", "card");
      const rHead = el("div", "section-head");
      const runbooks = run ? run.runbooks : [];
      rHead.appendChild(el("h2", "", "Runbook Details"));
      rHead.appendChild(el("span", "badge no-dot", String(runbooks.length)));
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
          const ul = el("ul", "bullet-list");
          for (const st of rb.steps) {
            ul.appendChild(
              el("li", "", "[" + st.step_type + "] " + st.title + " — " + st.description)
            );
          }
          item.appendChild(ul);
          rbCard.appendChild(item);
        }
      }
      root.appendChild(rbCard);
    }

    function renderHistoryPage(root) {
      const card = el("section", "card");
      const head = el("div", "section-head");
      head.appendChild(el("h2", "", "Persisted Runs"));
      head.appendChild(el("span", "badge no-dot", String(cachedRuns.length)));
      card.appendChild(head);

      if (!cachedRuns.length) {
        card.appendChild(
          buildEmptyState(
            "No runs recorded yet",
            "Trigger a scan from the top bar to persist your first pipeline run.",
            "Run Dry-Run Scan",
            () => triggerScan("dry_run")
          )
        );
      } else {
        const wrap = el("div", "table-wrap");
        const table = el("table");
        const thead = el("thead");
        const hr = el("tr");
        for (const col of ["When", "Status", "Anomalies", "Runbooks", "Open"]) {
          hr.appendChild(el("th", "", col));
        }
        thead.appendChild(hr);
        table.appendChild(thead);
        const tbody = el("tbody");
        for (const r of cachedRuns) {
          const tr = el("tr");
          const tdTime = el("td");
          tdTime.title = formatTime(r.started_at);
          tdTime.textContent = relativeTime(r.started_at) + " · " + formatTime(r.started_at);
          tr.appendChild(tdTime);
          const tdSt = el("td");
          tdSt.appendChild(el("span", "badge " + badgeTone(r.status), labelFor(r.status)));
          tr.appendChild(tdSt);
          const rAnom = String(r.anomaly_report ? r.anomaly_report.anomaly_count : 0);
          tr.appendChild(el("td", "", rAnom));
          tr.appendChild(el("td", "", String(r.runbooks.length)));
          const tdAct = el("td");
          const grp = el("div", "link-group");
          for (const [label, path] of [
            ["Overview", "/"],
            ["Approvals", "/approvals"],
            ["Diagnostics", "/diagnostics"]
          ]) {
            const link = el("a", "btn-link btn-sm", label);
            link.href = path + "?run_id=" + encodeURIComponent(r.run_id);
            grp.appendChild(link);
          }
          tdAct.appendChild(grp);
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
      const run = getCurrentRun();
      syncNavLinks(run);
      updateRunPill(run);
      updateNavPendingCount(extractActionItems(run).filter((x) => x.canDecide).length);

      const root = document.getElementById("page-root");
      root.replaceChildren();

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
        document.getElementById("last-updated").textContent = new Date().toLocaleTimeString();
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
