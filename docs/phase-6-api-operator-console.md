# Phase 6 — FastAPI Backend & Multi-Page Operator Console

**Project:** SentinelIOps — Intelligent Observability and Supervised AIOps Remediation Platform  
**Status:** Implemented and tested  
**Scope:** FastAPI application (`src/sentinelops/api/app.py`, `schemas.py`), fail-closed approver authorization, sequential human decision merging, and the multi-page English operator web UI (`src/sentinelops/api/ui.py`).

---

## 1. Overview

Phase 6 exposes the SentinelIOps pipeline, SQLite history, periodic monitor controls, and human approval workflow over HTTP and a structured multi-page web console.

## 2. FastAPI Backend

**Files:** `src/sentinelops/api/app.py`, `src/sentinelops/api/schemas.py`

### 2.1 Application Factory and Lifecycle

- `create_app(...)` wires explicit dependencies for testability (`tests/integration/test_api.py`).
- `create_default_app()` loads `Settings`, initializes `SQLiteStore`, `PrometheusClient`, `docker.from_env()`, `DockerHealthCollector(monitored_containers=...)`, `create_docker_remediation_orchestrator(...)`, `MonitoringRunner`, and closes `prometheus_client` and `docker_client` cleanly on shutdown.
- `SetApproverAuthorizer` enforces `AUTHORIZED_APPROVERS` (fail-closed when empty).

### 2.2 Sequential Decision Merging

When a runbook contains multiple actionable steps for the same or different containers, operators can approve or reject them one at a time via `POST /api/v1/runbooks/{runbook_id}/decision`.

`app.py` uses `_merge_prior_terminal_steps` and `_derive_live_execution_status` so prior terminal step outcomes (`succeeded`, `approval_rejected`) are preserved across sequential decisions instead of being overwritten when `resume_execution` evaluates the next step. Re-submitting a decision for an already-consumed step returns HTTP `409 Conflict`.

### 2.3 API Endpoints

| Method & Path | Purpose |
|---|---|
| `GET /`, `/approvals`, `/diagnostics`, `/history` | Multi-page HTML operator console |
| `GET /health` | API, monitor loop state, and live infrastructure health snapshot |
| `POST /api/v1/monitor/start`, `/stop` | Start or stop `MonitoringRunner` |
| `POST /api/v1/pipeline/run` | Trigger `dry_run` or `live` pipeline scan and persist report |
| `GET /api/v1/pipelines`, `/api/v1/pipelines/{run_id}` | List or fetch persisted `PipelineReport` runs |
| `GET /api/v1/runbooks`, `/api/v1/runbooks/{runbook_id}` | List or fetch persisted `RunbookReport` records |
| `POST /api/v1/runbooks/{runbook_id}/decision` | Submit `approved` or `rejected` decision bound to `execution_id` and `intent_fingerprint` |

## 3. Multi-Page English Operator Console

**File:** `src/sentinelops/api/ui.py`

The web UI is organized into four focused pages with a sticky sidebar, live pending-approval counter badge, persistent `?run_id=` navigation context, active run pill, and dismissible status banner:

- **Overview (`/`)**: Interactive 4-step pipeline stepper linking to Diagnostics/Approvals, pending-approval callout, KPI summary cards, and sorted infrastructure health tiles (unhealthy/degraded first).
- **Approvals (`/approvals`)**: Operator identity bar (stored in `localStorage`), filter tabs (`Pending`, `Completed`, `All`), optional `Show rollbacks (stop/unpause)` toggle (off by default), and remediation cards grouped by target container with AI explanations, optional decision reason, and live confirmation prompt.
- **Diagnostics & Runbooks (`/diagnostics`)**: Detected anomalies table, Agent 2 Ollama summary, Root Cause Analysis (`root_cause_analysis`), `evidence_correlations`, `additional_checks`, hypothesis cards with collapsible evidence, and generated runbook step lists.
- **History (`/history`)**: Persisted SQLite runs with relative + full timestamps and direct links to inspect any run across Overview, Approvals, or Diagnostics.
