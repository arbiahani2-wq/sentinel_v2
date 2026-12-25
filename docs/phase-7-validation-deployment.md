# Phase 7 — Validation & Deployment Guide

**Project:** SentinelIOps — Intelligent Observability and Supervised AIOps Remediation Platform

## 1. Prerequisites on WSL / Linux

- Python 3.12+ with optional Docker dependency installed: `python -m pip install -e ".[dev,docker]"` (add `langgraph` to use `ORCHESTRATOR_ENGINE=langgraph`: `python -m pip install -e ".[dev,docker,langgraph]"`)
- OpenTelemetry Demo running with the SentinelIOps overlay (`./scripts/otel_stack.sh dev` for the lightweight 6-container subset, or `./scripts/otel_stack.sh demo` for all 22 containers)
- Optional local Ollama instance reachable at `OLLAMA_BASE_URL` when `OLLAMA_ENABLED=true`

## 2. Environment Configuration (`.env`)

Copy `.env.example` to `.env` and set explicit safety allowlists before enabling `LIVE` remediation:

- `PROMETHEUS_URL=http://localhost:9090`
- `DATABASE_PATH=sentinelops.db`
- `MONITOR_ENABLED=false` (can be toggled live from the UI or `/api/v1/monitor/start`)
- `MONITOR_INTERVAL_SECONDS=60`
- `ORCHESTRATOR_ENGINE=classic` (`classic` or `langgraph`; `langgraph` requires `pip install -e ".[langgraph]"`)
- `REOBSERVE_DELAY_SECONDS=15` (wait time before the second observation in `langgraph` mode when a diagnosis is weak)
- `MONITORED_CONTAINERS=["prometheus","otel-collector","frontend","checkout","cart","valkey-cart"]` (optional allowlist for `DockerHealthCollector`)
- `ALLOWED_REMEDIATION_CONTAINERS=["checkout"]` (fail-closed: empty list disables all container restarts)
- `AUTHORIZED_APPROVERS=["operator@sentinelops"]` (fail-closed: empty list rejects all approval identities)
- `DOCKER_RESTART_TIMEOUT_SECONDS=10`
- `OLLAMA_ENABLED=false` (master toggle for optional local LLM enrichment)
- `OLLAMA_RUNBOOK_ENABLED=true` (Agent 3 runbook step explanations when `OLLAMA_ENABLED=true`)
- `OLLAMA_DIAGNOSTIC_ENABLED=false` (Agent 2 RCA using metrics, health, and bounded Docker state/logs)

## 3. CLI Validation Sequence

Run from the repository root inside your WSL virtual environment:

```bash
# 1. Verify code quality and offline test suite
ruff check src tests scripts/validate_pipeline.py
ruff format --check src tests scripts/validate_pipeline.py
pytest -v

# 2. Validate Agent 1 and Agent 2 individually
python scripts/validate_agent1.py --url http://localhost:9090
python scripts/validate_agent2.py --url http://localhost:9090

# 3. Validate the complete pipeline in safe dry-run mode
python scripts/validate_pipeline.py --url http://localhost:9090 --mode dry_run
```

## 4. FastAPI & Supervision UI

Start the API server and open `http://localhost:8000` in a browser:

```bash
uvicorn sentinelops.api.app:create_default_app --factory --host 0.0.0.0 --port 8000
```

Available endpoints:

- `GET /`, `/approvals`, `/diagnostics`, `/history` — Multi-page English supervision and incident/approval web console (`/approvals` is labeled **Incidents**)
- `GET /health` — API, monitor loop, and infrastructure health status
- `GET /api/v1/metrics/history` — Recent container metric series and active detection thresholds for the console charts
- `POST /api/v1/monitor/start` / `POST /api/v1/monitor/stop` — Start or stop periodic monitoring
- `POST /api/v1/pipeline/run` — Trigger a `dry_run` or `live` scan and persist the report
- `GET /api/v1/pipelines` / `GET /api/v1/pipelines/{run_id}` — Query persisted pipeline runs
- `GET /api/v1/runbooks` / `GET /api/v1/runbooks/{runbook_id}` — Query generated runbooks
- `POST /api/v1/runbooks/{runbook_id}/decision` — Submit an `approved` or `rejected` human decision bound to `execution_id` and `intent_fingerprint`

## 5. Controlled Chaos Demo & Calibration

1. Induce controlled stress or stop an allowlisted non-critical container (for example `checkout`) in the OpenTelemetry Demo stack.
2. Trigger **Live scan** from the console (`POST /api/v1/pipeline/run` with `{"mode": "live"}`).
3. Confirm the remediation step stops at `awaiting_approval` and no Docker restart has occurred yet.
4. Enter an identity listed in `AUTHORIZED_APPROVERS` and click **Approve & Execute LIVE**.
5. Verify the container restarts cleanly, `PostExecutionVerifier` reports `verified`, and re-submitting the same decision returns HTTP `409`.
6. Once Prometheus has accumulated sufficient historical samples (at least 10–20 points per metric), optionally enable `ewma_rules` and `isolation_forest_rules` in `config/detection_rules.toml`.
