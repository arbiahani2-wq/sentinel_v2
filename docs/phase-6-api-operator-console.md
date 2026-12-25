# Phase 6 — FastAPI Backend & Multi-Page Operator Console

**Project:** SentinelIOps — Intelligent Observability and Supervised AIOps Remediation Platform  
**Status:** Implemented and tested  
**Scope:** FastAPI application (`src/sentinelops/api/app.py`, `schemas.py`), metric history endpoint (`GET /api/v1/metrics/history`), fail-closed approver authorization, serialized human decision merging, and the multi-page English operator web UI (`src/sentinelops/api/ui.py` + `src/sentinelops/api/static/`).

---

## 1. Overview

Phase 6 exposes the SentinelIOps pipeline, SQLite history, periodic monitor controls, and human approval workflow over HTTP and a structured multi-page web console.

## 2. FastAPI Backend

**Files:** `src/sentinelops/api/app.py`, `src/sentinelops/api/schemas.py`

### 2.1 Application Factory and Lifecycle

- `create_app(...)` wires explicit dependencies for testability (`tests/integration/test_api.py`), including optional `history_provider: PrometheusHistoryCollector | None = None`.
- `create_default_app()` loads `Settings`, initializes `SQLiteStore`, `PrometheusClient`, `PrometheusHistoryCollector`, `docker.from_env()`, `DockerHealthCollector(monitored_containers=...)`, `create_docker_remediation_orchestrator(..., engine=active_settings.orchestrator_engine, reobserve_delay_seconds=active_settings.reobserve_delay_seconds)`, `MonitoringRunner`, and closes `prometheus_client` and `docker_client` cleanly on shutdown.
- `SetApproverAuthorizer` enforces `AUTHORIZED_APPROVERS` (fail-closed when empty).

### 2.2 Serialized Decision Merging

`POST /api/v1/runbooks/{runbook_id}/decision` runs under an `asyncio.Lock` (`decision_lock`) so concurrent requests within a single uvicorn process cannot read, execute, and save the same action twice.

When a runbook contains multiple actionable steps for the same or different containers, operators can approve or reject them one at a time. `app.py` uses `_merge_prior_terminal_steps` and `_derive_live_execution_status` so prior terminal step outcomes (`succeeded`, `approval_rejected`) are preserved across sequential decisions instead of being overwritten when `resume_execution` evaluates the next step. Re-submitting a decision for an already-consumed step returns HTTP `409 Conflict`.

### 2.3 API Endpoints

| Method & Path | Purpose |
|---|---|
| `GET /`, `/approvals`, `/diagnostics`, `/history` | Multi-page HTML operator console |
| `GET /health` | API, monitor loop state, and live infrastructure health snapshot |
| `GET /api/v1/metrics/history` | Recent container `(unix_time, value)` metric series (via `PrometheusHistoryCollector.timestamps`) and active warning/critical thresholds (`MetricHistoryResponse`) |
| `POST /api/v1/monitor/start`, `/stop` | Start or stop `MonitoringRunner` |
| `POST /api/v1/pipeline/run` | Trigger `dry_run` or `live` pipeline scan and persist report |
| `GET /api/v1/pipelines`, `/api/v1/pipelines/{run_id}` | List or fetch persisted `PipelineReport` runs |
| `GET /api/v1/runbooks`, `/api/v1/runbooks/{runbook_id}` | List or fetch persisted `RunbookReport` records |
| `POST /api/v1/runbooks/{runbook_id}/decision` | Submit `approved` or `rejected` decision bound to `execution_id` and `intent_fingerprint` |

## 3. Multi-Page English Operator Console

**Files:** `src/sentinelops/api/ui.py`, `src/sentinelops/api/static/console.html`, `src/sentinelops/api/static/console.css`, `src/sentinelops/api/static/console.js`

The HTML, CSS, and JavaScript live under `src/sentinelops/api/static/` (packaged via `[tool.setuptools.package-data]`) and are rendered by `ui.py`. The console supports light and dark themes (`sentinelops_theme` in `localStorage`) and a responsive mobile layout, with a sticky sidebar, live pending-approval counter badge, persistent `?run_id=` navigation context, and `<dialog>` confirmation modal for human decisions:

- **Overview (`/`)**: Interactive 4-step pipeline stepper linking to Diagnostics/Incidents, pending-approval callout, KPI summary cards, and sorted infrastructure health tiles (unhealthy/degraded first).
- **Incidents (`/approvals`)**: Incident list and detail view with approve/reject confirmation dialog, retry for failed actions, CPU/memory charts backed by `GET /api/v1/metrics/history`, and clear reporting when a run is missing or an action fails.
- **Diagnostics & Runbooks (`/diagnostics`)**: Detected anomalies table, Agent 2 Ollama summary, Root Cause Analysis (`root_cause_analysis`), `evidence_correlations`, `additional_checks`, hypothesis cards with collapsible evidence, and generated runbook step lists.
- **History (`/history`)**: Persisted SQLite runs with relative + full timestamps and direct links to inspect any run across Overview, Incidents, or Diagnostics.
