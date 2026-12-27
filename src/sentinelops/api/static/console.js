"use strict";

const PAGE_TITLES = {
  overview: "Overview",
  approvals: "Incidents",
  diagnostics: "Diagnostics & Runbooks",
  history: "Run history",
};
const ACTION_LABELS = {
  "docker.container.restart": "Restart container",
  "docker.container.start": "Start stopped container",
  "docker.container.stop": "Stop container",
  "docker.container.pause": "Pause container",
  "docker.container.unpause": "Resume paused container",
  "docker.container.scale_resources": "Increase CPU / memory limits",
};
const LABELS = {
  success: "Success", degraded: "Needs attention", failed: "Failed", blocked: "Blocked",
  healthy: "Healthy", unhealthy: "Unhealthy", unknown: "Unknown",
  awaiting_approval: "Awaiting approval", dry_run: "Awaiting approval",
  approval_rejected: "Rejected", succeeded: "Executed", skipped: "Skipped",
  verified: "Verified", not_verified: "Not verified", partial: "Partial",
  ready_for_review: "Ready for review", findings: "Findings", no_anomalies: "No anomalies",
  inconclusive: "Inconclusive", idle: "Not run",
};
const OK = ["success", "healthy", "verified", "succeeded", "no_anomalies", "ready_for_review"];
const ERR = ["failed", "blocked", "unhealthy", "not_verified", "critical"];
const WARN = ["degraded", "awaiting_approval", "dry_run", "partial", "findings", "inconclusive",
  "medium", "high"];
const OPERATOR_KEY = "sentinelops_operator_id";

const state = {
  runs: [],
  health: null,
  history: null,      // container samples for the charts
  selected: null,     // key of the incident on screen
  run: null,          // the run displayed on this page
  missingRun: null,   // run_id asked for in the URL but not found
  pinnedId: null,     // keeps approvals and diagnostics from changing under the reader
  showRollbacks: false,
  flash: null,        // result of the last operator request
  offline: null,
  signature: "",
  open: new Set(),    // expanded <details>, kept across re-renders
};

/* ---------- helpers ---------- */

const $ = (id) => document.getElementById(id);
const tone = (s) => (OK.includes(s) ? "ok" : ERR.includes(s) ? "err" : WARN.includes(s) ? "warn" : "");
const label = (s) => LABELS[s] || String(s || "").replace(/_/g, " ");
const plural = (n, word, many) => n + " " + (n === 1 ? word : many || word + "s");

const anomalyCount = (run) => (run && run.anomaly_report ? run.anomaly_report.anomalies.length : 0);

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node[key] = value;
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  // Text is always inserted as text nodes, never parsed as HTML.
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

const badge = (status, text) => el("span", { class: "badge " + tone(status) }, text || label(status));
const card = (cls, ...children) => el("section", { class: "card " + (cls || "") }, ...children);
const muted = (text) => el("p", { class: "muted" }, text);

function ago(iso) {
  const sec = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (sec < 60) return "just now";
  if (sec < 3600) return Math.floor(sec / 60) + " min ago";
  if (sec < 86400) return Math.floor(sec / 3600) + " h ago";
  return Math.floor(sec / 86400) + " d ago";
}
const when = (iso) => new Date(iso).toLocaleString();

function details(key, summary, ...children) {
  const node = el("details", { open: state.open.has(key) }, el("summary", {}, summary), ...children);
  node.ontoggle = () => (node.open ? state.open.add(key) : state.open.delete(key));
  return node;
}

function empty(title, text, ...buttons) {
  return card("empty", el("h2", {}, title), muted(text), el("div", { class: "actions" }, buttons));
}

async function api(path, options) {
  const resp = await fetch(path, options);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const detail = typeof data.detail === "string" ? data.detail : resp.statusText || "Server error";
    throw Object.assign(new Error(detail), { status: resp.status });
  }
  return data;
}

const post = (path, body) =>
  api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });

/* ---------- derived data ---------- */

const urlRunId = () => new URLSearchParams(location.search).get("run_id");
const linkTo = (path, runId) => (runId ? path + "?run_id=" + encodeURIComponent(runId) : path);

/* Show this run without fixing it in the URL, so Overview and History keep following new scans. */
function selectRun(runId) {
  const url = new URL(location.href);
  url.searchParams.delete("run_id");
  history.replaceState({}, "", url);
  state.pinnedId = runId;
}

/* A decision is saved as a new run that reuses the same runbooks. */
function newerCopy(run) {
  const ids = new Set(run.runbooks.map((rb) => rb.runbook_id));
  return state.runs.find(
    (other) =>
      other.run_id !== run.run_id &&
      new Date(other.started_at) > new Date(run.started_at) &&
      other.runbooks.some((rb) => ids.has(rb.runbook_id))
  );
}

function actionItems(run) {
  if (!run) return [];
  const report = run.executor_control_report;
  const results = new Map(
    (report ? report.execution_report.step_results : []).map((r) => [r.runbook_id + ":" + r.step_id, r])
  );
  const verification = new Map(
    (report && report.verification_report ? report.verification_report.step_results : []).map((v) => [
      v.runbook_id + ":" + v.step_id, v,
    ])
  );
  const superseded = Boolean(newerCopy(run));
  const items = [];
  for (const rb of run.runbooks) {
    for (const step of rb.steps) {
      if (!step.action_ref) continue;
      const key = rb.runbook_id + ":" + step.step_id;
      const result = results.get(key) || null;
      const status = result ? result.status : rb.status === "blocked" ? "blocked" : "awaiting_approval";
      const canDecide =
        !superseded &&
        rb.status === "ready_for_review" &&
        !(rb.blockers || []).length &&
        ["awaiting_approval", "dry_run", "failed"].includes(status);
      const untouched = !result || ["awaiting_approval", "dry_run"].includes(status);
      const hidden = step.step_type === "rollback" && untouched && !state.showRollbacks;
      items.push({ rb, step, result, status, canDecide, hidden, check: verification.get(key) });
    }
  }
  return items;
}

const openItems = (run) => actionItems(run).filter((i) => i.canDecide && !i.hidden);
const targets = (resources) => (resources || []).map((r) => r.replace(/^container:/, "")).join(", ") || "unknown target";

/* ---------- requests ---------- */

function flash(kind, text) {
  state.flash = { kind, text };
  renderNotices();
  if (kind !== "ok") window.scrollTo({ top: 0 });
}

async function refresh() {
  try {
    const [health, runs] = await Promise.all([api("/health"), api("/api/v1/pipelines?limit=50")]);
    state.health = health;
    state.runs = runs;
    state.offline = null;
    await resolveRun();
    if (ACTIVE_PAGE === "approvals") {
      // Charts are optional: the page stays usable when Prometheus has no history.
      state.history = await api("/api/v1/metrics/history").catch(() => null);
    }
    $("last-updated").textContent = new Date().toLocaleTimeString();
  } catch (err) {
    state.offline = "Cannot reach the server: " + err.message;
  }
  render();
}

async function resolveRun() {
  const followsLatest = ["overview", "history"].includes(ACTIVE_PAGE);
  const wanted = urlRunId() || (followsLatest ? null : state.pinnedId);
  state.missingRun = null;
  if (!wanted) {
    state.run = state.runs[0] || null;
  } else {
    state.run = state.runs.find((r) => r.run_id === wanted) || null;
    if (!state.run) {
      try {
        state.run = await api("/api/v1/pipelines/" + encodeURIComponent(wanted));
      } catch (err) {
        if (![404, 422].includes(err.status)) throw err;
        state.missingRun = wanted; // never substitute another run silently
      }
    }
  }
  if (state.run) state.pinnedId = state.run.run_id;
}

async function scan(mode, button) {
  button.disabled = true;
  flash("warn", "Scan in progress…");
  try {
    const report = await post("/api/v1/pipeline/run", { mode });
    selectRun(report.run_id);
    if (report.status === "failed") {
      flash("err", "Scan failed during " + label(report.failed_stage) + ": " + report.error);
    } else {
      flash("ok", "Scan finished: " + plural(anomalyCount(report), "anomaly", "anomalies") + ", " + plural(report.runbooks.length, "runbook") + ".");
    }
    await refresh();
  } catch (err) {
    flash("err", "Scan could not run: " + err.message);
  } finally {
    button.disabled = false;
  }
}

async function toggleMonitor() {
  const running = state.health && state.health.monitor.running;
  try {
    await post("/api/v1/monitor/" + (running ? "stop" : "start"));
    flash("ok", running ? "Automatic monitoring stopped." : "Automatic monitoring started.");
    await refresh();
  } catch (err) {
    flash("err", "Could not change monitoring: " + err.message);
  }
}

/* ---------- decision dialog ---------- */

let decision = null;

function openDecision(item, outcome) {
  const approve = outcome === "approved";
  decision = { item, outcome };
  const action = ACTION_LABELS[item.step.action_ref] || item.step.title;
  $("decision-title").textContent = (approve ? "Run: " : "Reject: ") + action;
  $("decision-summary").replaceChildren(
    el("dt", {}, "Target"), el("dd", { class: "mono" }, targets(item.rb.hypothesis.affected_resources)),
    el("dt", {}, "Risk"), el("dd", {}, badge(item.step.risk_level, item.step.risk_level)),
    el("dt", {}, "Because"), el("dd", {}, item.rb.hypothesis.title)
  );
  $("decision-warning").textContent = approve
    ? "This changes the real container immediately."
    : "A rejected step cannot be approved later.";
  $("decision-confirm").textContent = approve ? "Approve and execute" : "Reject step";
  $("decision-confirm").className = "btn " + (approve ? "primary" : "danger");
  $("decision-operator").value = localStorage.getItem(OPERATOR_KEY) || "";
  $("decision-reason").value = "";
  $("decision-error").hidden = true;
  $("decision-dialog").showModal();
}

async function submitDecision(event) {
  event.preventDefault();
  const { item, outcome } = decision;
  const operator = $("decision-operator").value.trim();
  const button = $("decision-confirm");
  const error = $("decision-error");
  if (!operator) {
    error.textContent = "Enter your operator ID.";
    error.hidden = false;
    $("decision-operator").focus();
    return;
  }
  button.disabled = true;
  error.hidden = true;
  try {
    const updated = await post("/api/v1/runbooks/" + item.rb.runbook_id + "/decision", {
      step_id: item.step.step_id,
      outcome,
      decided_by: operator,
      reason: $("decision-reason").value.trim() || null,
    });
    localStorage.setItem(OPERATOR_KEY, operator);
    $("decision-dialog").close();
    selectRun(updated.run_id);
    reportOutcome(updated, item);
    await refresh();
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  } finally {
    button.disabled = false;
  }
}

/* Report what happened to this step, not only that the request succeeded. */
function reportOutcome(run, item) {
  const after = actionItems(run).find(
    (i) => i.rb.runbook_id === item.rb.runbook_id && i.step.step_id === item.step.step_id
  );
  const action = ACTION_LABELS[item.step.action_ref] || item.step.title;
  const target = targets(item.rb.hypothesis.affected_resources);
  const result = after && after.result;
  if (!result) {
    flash("err", action + " on " + target + ": " + (run.error || "no result was returned."));
  } else if (result.status === "approval_rejected") {
    flash("ok", "Rejected and recorded: " + action + " on " + target + ".");
  } else if (result.status !== "succeeded") {
    flash("err", action + " on " + target + " did NOT succeed. " + (result.error || label(result.status)));
  } else if (!after.check || after.check.status !== "verified") {
    flash("warn", action + " ran on " + target + ", but recovery is not confirmed" +
      (after.check ? ": " + after.check.summary : "."));
  } else {
    flash("ok", action + " succeeded on " + target + " and health is verified.");
  }
}

/* ---------- shared rendering ---------- */

function renderNotices() {
  const box = $("notices");
  const nodes = [];
  if (state.offline) nodes.push(el("div", { class: "notice err", role: "alert" }, state.offline));
  if (state.flash) {
    nodes.push(
      el("div", { class: "notice " + state.flash.kind, role: state.flash.kind === "err" ? "alert" : "status" },
        el("span", {}, state.flash.text),
        el("button", { class: "btn quiet small", onclick: () => { state.flash = null; renderNotices(); } }, "Dismiss"))
    );
  }
  const run = state.run;
  if (run && ["approvals", "diagnostics"].includes(ACTIVE_PAGE)) {
    const replacement = newerCopy(run);
    const latest = state.runs[0];
    const target = replacement || (latest && latest.run_id !== run.run_id && new Date(latest.started_at) > new Date(run.started_at) ? latest : null);
    if (target) {
      nodes.push(
        el("div", { class: "notice warn" },
          el("span", {}, replacement
            ? "This run was updated by a later decision. Its actions are read-only."
            : "You are reading an older run (" + ago(run.started_at) + ")."),
          el("button", { class: "btn small", onclick: () => { selectRun(target.run_id); refresh(); } },
            "Open the latest"))
      );
    }
  }
  if (run && run.status === "failed") {
    nodes.push(el("div", { class: "notice err", role: "alert" },
      "This scan failed during " + label(run.failed_stage) + ": " + run.error));
  }
  box.replaceChildren(...nodes);
}

function renderChrome() {
  $("page-title").textContent = PAGE_TITLES[ACTIVE_PAGE];
  const run = state.run;
  $("run-context").textContent = run ? "Run from " + when(run.started_at) + " · " + ago(run.started_at) : "";

  const monitor = state.health && state.health.monitor;
  const running = Boolean(monitor && monitor.running);
  const status = $("monitor-badge");
  status.textContent = running ? "Auto" : "Manual";
  status.className = "badge " + (monitor && monitor.last_error ? "err" : running ? "ok" : "");
  status.title = (monitor && monitor.last_error) || "";
  const button = $("monitor-btn");
  button.disabled = !(monitor && monitor.configured);
  button.textContent = running ? "Stop monitoring" : "Start monitoring";

  const count = openItems(state.runs[0]).length;
  const nav = $("nav-pending-badge");
  nav.textContent = String(count);
  nav.hidden = count === 0;

  // Only carry a run_id across pages when the reader chose one.
  document.querySelectorAll("a[data-nav]").forEach((a) => {
    a.href = linkTo(a.getAttribute("href").split("?")[0], urlRunId());
  });
}

const noRun = () =>
  empty("No scan yet", "Run a first scan to see the state of your services.",
    el("button", { class: "btn primary", onclick: (e) => scan("dry_run", e.target) }, "Run scan"));

/* ---------- incidents: list and detail ---------- */

const SEVERITY_RANK = { critical: 4, high: 3, medium: 2, low: 1 };
const CHARTS = [
  { metric: "memory_utilization_ratio", title: "Memory", scale: 100 },
  { metric: "cpu_utilization_percent", title: "CPU", scale: 1 },
];
const METRIC_NAMES = {
  memory_utilization_ratio: "Memory",
  cpu_utilization_percent: "CPU",
  error_rate_percent: "Error rate",
  latency_p95_ms: "Latency p95",
};

const formatMetric = (name, value) =>
  name === "memory_utilization_ratio" ? Math.round(value * 100) + "%"
    : name === "latency_p95_ms" ? Math.round(value) + " ms"
      : Number(value).toFixed(1) + "%";

/* One incident per probable cause of the displayed scan. */
function incidentsOf(run) {
  const diag = run.diagnostic_report;
  const anomalies = run.anomaly_report ? run.anomaly_report.anomalies : [];
  const items = actionItems(run);
  return (diag ? diag.hypotheses : []).map((h) => {
    const runbook = run.runbooks.find((rb) => rb.hypothesis.hypothesis_id === h.hypothesis_id);
    const actions = runbook ? items.filter((i) => i.rb.runbook_id === runbook.runbook_id && !i.hidden) : [];
    const related = anomalies.filter((a) => (h.anomaly_ids || []).includes(a.anomaly_id));
    related.sort((a, b) => SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity]);
    const resource = (h.affected_resources || [])[0] || "";
    const has = (status) => actions.some((i) => i.status === status);
    const done = actions.filter((i) => i.status === "succeeded");

    let status = ["", "To investigate", 0];
    if (has("failed")) status = ["failed", "Failed", 3];
    else if (done.length) {
      status = done.every((i) => i.check && i.check.status === "verified")
        ? ["verified", "Verified", 0] : ["partial", "Executed", 1];
    } else if (actions.some((i) => i.canDecide)) status = ["awaiting_approval", "Awaiting approval", 2];
    else if (has("approval_rejected")) status = ["approval_rejected", "Rejected", 0];

    return {
      key: h.code + "|" + (h.affected_resources || []).join(","),
      h, runbook, actions, related, status,
      severity: related.length ? related[0].severity : "medium",
      container: resource.startsWith("container:") ? resource.slice("container:".length) : null,
    };
  }).sort((a, b) => b.status[2] - a.status[2] || SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity]);
}

const selectedKey = () => decodeURIComponent(location.hash.slice(1));

function svg(tag, attrs, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs || {})) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

const seriesFor = (container, metric) =>
  (state.history && state.history.containers[container] && state.history.containers[container][metric]) || [];

function sparkline(incident) {
  const metric = incident.related.some((a) => a.metric_name.startsWith("cpu"))
    ? "cpu_utilization_percent" : "memory_utilization_ratio";
  const points = incident.container ? seriesFor(incident.container, metric) : [];
  if (points.length < 2) return null;
  const values = points.map((p) => p[1]);
  const top = Math.max(...values, metric.startsWith("memory") ? 1 : 100);
  const first = points[0][0];
  const span = points[points.length - 1][0] - first || 1;
  const path = points.map((p) => ((p[0] - first) / span) * 72 + "," + (22 - (p[1] / top) * 20)).join(" ");
  return svg("svg", { class: "spark " + incident.severity, viewBox: "0 0 72 24", "aria-hidden": "true" },
    svg("polyline", { points: path }));
}

function chart(container, spec) {
  const points = seriesFor(container, spec.metric).map((p) => [p[0], p[1] * spec.scale]);
  const title = spec.title + " · last hour";
  if (points.length < 2) {
    return card("chart", el("h3", {}, title), muted("Not enough history for this container."));
  }
  const limits = state.history.thresholds[spec.metric] || {};
  const warning = limits.warning * spec.scale;
  const critical = limits.critical * spec.scale;
  const values = points.map((p) => p[1]);
  const top = Math.max(100, ...values);
  const [first, last] = [points[0][0], points[points.length - 1][0]];
  // A narrower drawing on phones keeps the axis labels readable once scaled.
  const [width, height, left, bottom] = [innerWidth < 560 ? 340 : 600, 190, 38, 22];
  const x = (t) => left + ((t - first) / (last - first || 1)) * (width - left - 8);
  const y = (v) => 8 + (1 - v / top) * (height - bottom - 8);
  const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const current = values[values.length - 1];
  const level = current >= critical ? "err" : current >= warning ? "warn" : "ok";
  const line = points.map((p) => x(p[0]) + "," + y(p[1])).join(" ");

  const marks = [];
  for (const tick of [0, 50, 100]) {
    marks.push(svg("line", { class: "grid", x1: left, x2: width - 8, y1: y(tick), y2: y(tick) }),
      svg("text", { x: left - 6, y: y(tick) + 4, "text-anchor": "end" }, tick + "%"));
  }
  for (const [cls, value] of [["limit-warn", warning], ["limit-err", critical]]) {
    if (Number.isFinite(value)) marks.push(svg("line", { class: cls, x1: left, x2: width - 8, y1: y(value), y2: y(value) }));
  }

  const readout = el("span", { class: "muted small-text" },
    "Peak " + Math.round(Math.max(...values)) + "% · limits " + Math.round(warning) + "% / " + Math.round(critical) + "%");
  const cursor = svg("line", { class: "cursor", y1: 8, y2: height - bottom, x1: -9, x2: -9 });
  const graph = svg("svg", { viewBox: "0 0 " + width + " " + height, role: "img",
    "aria-label": title + ": now " + Math.round(current) + "%, peak " + Math.round(Math.max(...values)) + "%" },
    ...marks,
    svg("polygon", { class: "area", points: x(first) + "," + y(0) + " " + line + " " + x(last) + "," + y(0) }),
    svg("polyline", { class: "line", points: line }),
    svg("circle", { class: "dot", cx: x(last), cy: y(current), r: 4 }),
    cursor,
    svg("text", { x: left, y: height - 5 }, clock(first)),
    svg("text", { x: width - 8, y: height - 5, "text-anchor": "end" }, clock(last)));
  graph.onpointermove = (event) => {
    const box = graph.getBoundingClientRect();
    const at = ((event.clientX - box.left) / box.width) * width;
    const near = points.reduce((a, b) => (Math.abs(x(b[0]) - at) < Math.abs(x(a[0]) - at) ? b : a));
    cursor.setAttribute("x1", x(near[0]));
    cursor.setAttribute("x2", x(near[0]));
    readout.textContent = clock(near[0]) + " · " + near[1].toFixed(1) + "%";
  };

  return card("chart " + level,
    el("div", { class: "row" }, el("h3", {}, title), badge(level === "ok" ? "healthy" : level === "warn" ? "medium" : "critical", "Now " + Math.round(current) + "%")),
    graph,
    readout);
}

function timeline(run, incident) {
  const check = incident.actions.find((i) => i.check && i.status === "succeeded");
  const decided = incident.actions.some((i) => ["succeeded", "approval_rejected"].includes(i.status));
  const failed = incident.status[0] === "failed";
  const clock = (iso) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "");
  const stage = (kind, name, text) => el("li", { class: "stage " + kind }, el("strong", {}, name), el("span", { class: "muted small-text" }, text));
  return el("ol", { class: "pipeline" },
    stage("ok", "Detected", clock(run.anomaly_report && run.anomaly_report.started_at)),
    stage("ok", "Analyzed", clock(run.diagnostic_report && run.diagnostic_report.completed_at)),
    failed ? stage("err", "Action failed", "See below")
      : decided ? stage("ok", "Decided", "Recorded")
        : incident.actions.length ? stage("warn", "Awaiting approval", "Your decision")
          : stage("", "No action", "Investigate by hand"),
    incident.status[0] === "verified" ? stage("ok", "Verified", clock(check.check.verified_at))
      : stage(check ? "warn" : "", check ? "Not confirmed" : "Verification", check ? check.check.summary : "After an action"));
}

function incidentDetail(run, incident) {
  const { h, runbook } = incident;
  const ai = (run.diagnostic_report && run.diagnostic_report.enrichment) || {};
  const explanation = (ai.hypothesis_explanations || []).find((x) => x.hypothesis_id === h.hypothesis_id);
  const service = run.anomaly_report ? incident.related.filter((a) => a.resource_type === "service") : [];
  return [
    el("a", { class: "btn small back", href: "#" }, "← All incidents"),
    el("div", { class: "stack" },
      el("h2", { class: "detail-title" }, h.title),
      el("div", { class: "actions" },
        badge(incident.severity, incident.severity),
        badge(incident.status[0], incident.status[1]),
        el("span", { class: "mono" }, targets(h.affected_resources)))),
    card("", timeline(run, incident)),
    incident.container
      ? el("div", { class: "charts" }, CHARTS.map((spec) => chart(incident.container, spec)))
      : service.length
        ? card("", el("h3", {}, "Measured at scan time"),
            el("ul", { class: "bullets" }, service.map((a) => el("li", {}, (METRIC_NAMES[a.metric_name] || a.metric_name) + ": " + formatMetric(a.metric_name, a.observed_value)))))
        : null,
    card("",
      el("div", { class: "row" }, el("h3", {}, "Probable cause"), badge("", h.confidence + " confidence")),
      el("p", {}, h.summary),
      explanation ? el("div", { class: "ai" }, "AI: " + explanation.explanation) : null,
      ai.root_cause_analysis ? el("div", { class: "ai" }, "AI root cause for this scan: " + ai.root_cause_analysis) : null,
      details("ev:" + h.hypothesis_id, "Evidence (" + h.evidence.length + ")",
        el("ul", { class: "bullets" }, h.evidence.map((e) => el("li", {}, e.description + " (" + e.source + ")")))),
      runbook
        ? details("rb:" + h.hypothesis_id, "Investigation steps (" + plural(runbook.steps.length, "step") + ")",
            el("ol", { class: "bullets" }, runbook.steps.map((s) => el("li", {}, el("strong", {}, s.title), " — " + s.description))))
        : null),
    ...incident.actions.map(actionCard),
  ];
}

function incidentsPage(run) {
  if (!run) return [noRun()];
  const incidents = incidentsOf(run);
  if (!incidents.length) return [empty("No incident in this scan", "Nothing abnormal was diagnosed.")];
  const wanted = incidents.find((i) => i.key === selectedKey());
  // Keep the incident on screen when a decision or a poll changes the order.
  const current = wanted || incidents.find((i) => i.key === state.selected) || incidents[0];
  state.selected = current.key;
  const list = el("nav", { class: "incident-list", "aria-label": "Incidents" },
    incidents.map((incident) => {
      const top = incident.related[0];
      return el("a", {
        class: "incident " + incident.severity + (incident === current ? " selected" : ""),
        href: "#" + encodeURIComponent(incident.key),
        "aria-current": incident === current ? "true" : null,
      },
        el("strong", {}, incident.h.title),
        el("span", { class: "mono" }, targets(incident.h.affected_resources) +
          (top ? " · " + formatMetric(top.metric_name, top.observed_value) : "")),
        el("span", { class: "row" }, badge(incident.status[0], incident.status[1]), sparkline(incident)));
    }),
    el("label", { class: "actions small-text" },
      el("input", { type: "checkbox", checked: state.showRollbacks,
        onchange: (e) => { state.showRollbacks = e.target.checked; render(true); } }),
      "Show rollback actions"));
  return [el("div", { class: "split" + (wanted ? " chosen" : "") },
    list, el("div", { class: "detail" }, incidentDetail(run, current)))];
}

/* ---------- pages ---------- */

function overviewPage(run) {
  const infra = state.health && state.health.infrastructure;
  const components = Object.entries((infra && infra.components) || {});
  const unwell = components.filter(([, c]) => c.status !== "healthy");
  const pending = openItems(run);
  const anomalies = anomalyCount(run);
  const failed = actionItems(run).filter((i) => i.status === "failed");

  let verdict = ["ok", "Everything looks healthy", "No action is waiting for you."];
  if (!infra) verdict = ["err", "Health is unavailable", "Check that Prometheus and Docker are running."];
  else if (failed.length) verdict = ["err", plural(failed.length, "action") + " failed", "Open Incidents to read the error and retry."];
  else if (pending.length) verdict = ["warn", plural(pending.length, "action") + " waiting for your decision", "Nothing runs until you approve it."];
  else if (unwell.length) verdict = ["warn", plural(unwell.length, "component") + " not healthy", "See the list below, then run a scan."];
  else if (!run) verdict = ["", "No scan yet", "Run a scan to look for anomalies."];

  const hero = card("hero " + verdict[0],
    el("div", { class: "row" },
      el("div", { class: "stack" }, el("h2", {}, verdict[1]), muted(verdict[2])),
      pending.length || failed.length
        ? el("a", { class: "btn primary", href: linkTo("/approvals", urlRunId()) }, "Review actions")
        : null));

  const kpi = (title, value, path, level) =>
    el("a", { class: "card kpi " + level, href: linkTo(path, urlRunId()) },
      el("span", { class: "muted small-text" }, title), el("span", { class: "kpi-value" }, value));

  const stage = (name, status, text) =>
    el("li", { class: "stage " + tone(status) },
      el("strong", {}, name), el("span", {}, label(status)), el("span", { class: "muted small-text" }, text));

  const report = run && run.executor_control_report;
  const diag = run && run.diagnostic_report;
  const rank = { unhealthy: 0, degraded: 1, unknown: 2, healthy: 3 };
  components.sort((a, b) => rank[a[1].status] - rank[b[1].status]);

  return [
    hero,
    el("div", { class: "kpis" },
      kpi("Healthy", infra ? components.length - unwell.length + "/" + components.length : "–", "/",
        !infra ? "" : unwell.length ? "warn" : "ok"),
      kpi("Anomalies", run ? String(anomalies) : "–", "/diagnostics", !run ? "" : anomalies ? "warn" : "ok"),
      kpi("To decide", String(pending.length), "/approvals", pending.length ? "warn" : "")),
    card("",
      el("h2", {}, "Latest pipeline"),
      el("ol", { class: "pipeline" },
        stage("Detect", run && run.anomaly_report ? (anomalies ? "findings" : "no_anomalies") : "idle", plural(anomalies, "anomaly", "anomalies")),
        stage("Diagnose", diag ? diag.diagnostic_status : "idle", plural(diag ? diag.hypotheses.length : 0, "hypothesis", "hypotheses")),
        stage("Plan", run && run.runbooks.length ? run.runbooks[0].status : "idle", plural(run ? run.runbooks.length : 0, "runbook")),
        stage("Fix", report ? report.execution_report.status : "idle",
          report && report.verification_report ? "Check: " + label(report.verification_report.overall_status) : "Nothing executed"))),
    card("",
      el("div", { class: "row" }, el("h2", {}, "Components"), infra ? badge(infra.overall_status) : null),
      components.length
        ? el("ul", { class: "list" }, components.map(([name, check]) =>
            el("li", {},
              el("div", {},
                el("div", { class: "mono" }, name.replace(/^container:/, "")),
                el("div", { class: "muted small-text" }, check.message || "")),
              badge(check.status))))
        : muted("No component is reporting.")),
  ];
}

function actionCard(item) {
  const { rb, step, result, status, canDecide, check } = item;
  const explanation = rb.enrichment && (rb.enrichment.step_explanations || []).find((x) => x.step_id === step.step_id);
  const cls = status === "failed" ? "err" : status === "succeeded" ? "ok" : canDecide ? "open" : "";
  return card("action " + cls,
    el("div", { class: "row" },
      el("h3", {}, ACTION_LABELS[step.action_ref] || step.title),
      el("div", { class: "actions" },
        step.step_type === "rollback" ? badge("", "Rollback") : null,
        badge(step.risk_level, step.risk_level + " risk"),
        badge(status))),
    el("dl", { class: "facts" },
      el("dt", {}, "Target"), el("dd", { class: "mono" }, targets(rb.hypothesis.affected_resources)),
      el("dt", {}, "Why"), el("dd", {}, rb.hypothesis.title + " · " + rb.hypothesis.confidence + " confidence"),
      el("dt", {}, "Effect"), el("dd", {}, step.description)),
    explanation ? el("div", { class: "ai" }, "AI explanation: " + explanation.explanation) : null,
    result && status === "failed" ? el("div", { class: "notice err" }, result.error) : null,
    result && status === "succeeded" ? muted(result.output_summary || "") : null,
    result && status === "blocked" ? muted(result.error || "") : null,
    check && status === "succeeded" ? el("div", {}, badge(check.status), " ", el("span", { class: "muted" }, check.summary)) : null,
    canDecide
      ? el("div", { class: "actions" },
          el("button", { class: "btn primary", onclick: () => openDecision(item, "approved") },
            status === "failed" ? "Retry…" : "Approve…"),
          el("button", { class: "btn danger", onclick: () => openDecision(item, "rejected") }, "Reject…"))
      : null,
    details("tech:" + rb.runbook_id + ":" + step.step_id, "Technical details",
      el("p", { class: "mono" }, "action=" + step.action_ref + " · step=" + step.step_id),
      result && result.intent_fingerprint ? el("p", { class: "mono" }, "fingerprint=" + result.intent_fingerprint) : null));
}

function diagnosticsPage(run) {
  if (!run) return [noRun()];
  const anomalies = run.anomaly_report ? run.anomaly_report.anomalies : [];
  const diag = run.diagnostic_report;
  const ai = (diag && diag.enrichment) || {};
  const explanations = new Map((ai.hypothesis_explanations || []).map((x) => [x.hypothesis_id, x.explanation]));
  const cell = (name, ...content) => el("td", { "data-label": name }, ...content);
  const bulletBlock = (title, lines) =>
    lines && lines.length
      ? el("div", { class: "stack" }, el("h3", {}, title), el("ul", { class: "bullets" }, lines.map((l) => el("li", {}, l))))
      : null;

  const hypotheses = (diag ? diag.hypotheses : []).map((h) => {
    const runbook = run.runbooks.find((rb) => rb.hypothesis.hypothesis_id === h.hypothesis_id);
    return card("",
      el("div", { class: "row" },
        el("h3", {}, h.title),
        el("div", { class: "actions" }, badge("", h.confidence + " confidence"), runbook ? badge(runbook.status) : null)),
      el("p", { class: "mono" }, targets(h.affected_resources)),
      el("p", {}, h.summary),
      explanations.has(h.hypothesis_id) ? el("div", { class: "ai" }, "AI: " + explanations.get(h.hypothesis_id)) : null,
      details("ev:" + h.hypothesis_id, "Evidence (" + h.evidence.length + ")",
        el("ul", { class: "bullets" }, h.evidence.map((e) => el("li", {}, e.description + " (" + e.source + ")")))),
      runbook
        ? details("rb:" + h.hypothesis_id, "Runbook (" + plural(runbook.steps.length, "step") + ")",
            el("ol", { class: "bullets" }, runbook.steps.map((s) =>
              el("li", {}, el("strong", {}, s.title), " — " + s.description))))
        : null);
  });

  return [
    card("",
      el("div", { class: "row" }, el("h2", {}, "Anomalies"), badge(anomalies.length ? "findings" : "no_anomalies", String(anomalies.length))),
      anomalies.length
        ? el("div", { class: "table-wrap" }, el("table", { class: "stackable" },
            el("thead", {}, el("tr", {}, ["Severity", "Resource", "Metric", "Value", "Method"].map((h) => el("th", {}, h)))),
            el("tbody", {}, anomalies.map((a) => el("tr", {},
              cell("Severity", badge(a.severity, a.severity)),
              cell("Resource", el("span", { class: "mono" }, a.resource_name)),
              cell("Metric", el("span", { class: "mono" }, a.metric_name)),
              cell("Value", Number(a.observed_value).toLocaleString(undefined, { maximumFractionDigits: 3 })),
              cell("Method", label(a.detection_method)))))))
        : muted("No metric anomaly in this run.")),
    ai.summary || ai.root_cause_analysis
      ? card("",
          el("h2", {}, "AI analysis"),
          ai.summary ? el("p", {}, ai.summary) : null,
          ai.root_cause_analysis ? el("div", { class: "ai" }, "Probable root cause: " + ai.root_cause_analysis) : null,
          bulletBlock("Evidence correlations", ai.evidence_correlations),
          bulletBlock("Additional checks", ai.additional_checks))
      : null,
    el("h2", {}, "Probable causes"),
    ...(hypotheses.length ? hypotheses : [card("", muted("No hypothesis was recorded for this run."))]),
  ];
}

function historyPage() {
  if (!state.runs.length) return [noRun()];
  const cell = (name, ...content) => el("td", { "data-label": name }, ...content);
  return [
    card("",
      el("div", { class: "row" }, el("h2", {}, "Last " + plural(state.runs.length, "run")), muted("Newest first")),
      el("div", { class: "table-wrap" }, el("table", { class: "stackable" },
        el("thead", {}, el("tr", {}, ["When", "Result", "Anomalies", "Runbooks", "Open"].map((h) => el("th", {}, h)))),
        el("tbody", {}, state.runs.map((r) => el("tr", {},
          cell("When", el("span", { title: when(r.started_at) }, ago(r.started_at))),
          cell("Result", badge(r.status)),
          cell("Anomalies", String(anomalyCount(r))),
          cell("Runbooks", String(r.runbooks.length)),
          cell("Open", el("span", { class: "actions" },
            el("a", { class: "btn small", href: linkTo("/diagnostics", r.run_id) }, "Diagnosis"),
            el("a", { class: "btn small", href: linkTo("/approvals", r.run_id) }, "Incidents")))))))))];
}

const PAGES = {
  overview: overviewPage,
  approvals: incidentsPage,
  diagnostics: diagnosticsPage,
  history: historyPage,
};

/* Rebuild the page only when the data changed, so polling does not disturb the reader. */
function render(force) {
  renderChrome();
  renderNotices();
  const components = (state.health && state.health.infrastructure && state.health.infrastructure.components) || null;
  const signature = JSON.stringify([
    state.run, state.missingRun, state.runs.map((r) => r.run_id), state.history,
    components && Object.entries(components).map(([n, c]) => [n, c.status, c.message]),
  ]);
  if (!force && signature === state.signature) return;
  if (!state.health && state.offline) return;
  state.signature = signature;
  const nodes = state.missingRun
    ? [empty("Run not found", "No run has the ID " + state.missingRun + ".",
        el("button", { class: "btn primary", onclick: () => { selectRun(null); refresh(); } }, "Open the latest run"))]
    : PAGES[ACTIVE_PAGE](state.run);
  document.body.classList.toggle("wide", ACTIVE_PAGE === "approvals");
  $("page-root").replaceChildren(...nodes.filter(Boolean));
}

/* ---------- start ---------- */

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme-btn").textContent = theme === "dark" ? "Light theme" : "Dark theme";
}

$("theme-btn").onclick = () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("sentinelops_theme", next);
  setTheme(next);
};
setTheme(document.documentElement.dataset.theme);
$("monitor-btn").onclick = toggleMonitor;
$("btn-dry").onclick = (e) => scan("dry_run", e.currentTarget);
$("btn-live").onclick = (e) => scan("live", e.currentTarget);
$("decision-form").onsubmit = submitDecision;
$("decision-cancel").onclick = () => $("decision-dialog").close();

window.onhashchange = () => { render(true); window.scrollTo({ top: 0 }); };

refresh();
setInterval(() => {
  if (!document.hidden && !$("decision-dialog").open) refresh();
}, 15000);
