# SentinelIOps

**Intelligent Observability and Supervised AIOps Remediation Platform**

SentinelIOps is a Python-based AIOps project designed to monitor a simulated microservices environment, detect abnormal behavior, support incident diagnosis, generate remediation runbooks (with optional local LLM enrichment), and perform controlled remediation with human approval.

The project is being developed incrementally. On the `develop` branch, the platform is implemented and tested with unit, integration, and LLM test suites: observability and health monitoring (Phase 1), four anomaly-detection methods (Phase 2), the four agents with independent Ollama feature flags and evidence-based RCA support in Agent 2 (Phase 3), the Python orchestrator, SQLite persistence, and periodic monitoring loop (Phase 4), the allowlisted Docker remediation executor and safety gates (Phase 5), and the FastAPI backend with a multi-page English operator console (Phase 6). Full live calibration against the complete OpenTelemetry Demo stack (Phase 7) remains ongoing.

## Project goals

SentinelIOps aims to provide an end-to-end supervised AIOps workflow:

1. Observe application and infrastructure behavior.
2. Collect and normalize metrics.
3. Evaluate infrastructure health.
4. Detect abnormal metric behavior.
5. Diagnose incidents and identify probable causes.
6. Generate remediation runbooks.
7. Require explicit human approval before a state-changing operation.
8. Execute only allowlisted remediation actions.
9. Verify whether the remediation resolved the incident.

The long-term architecture contains exactly four AI agents:

- **Anomaly Detector** — interprets detection results and contributes to incident identification.
- **Diagnostician** — investigates an incident and proposes a probable root cause.
- **Runbook Generator** — prepares a structured remediation proposal.
- **Controlled Executor** — performs only approved, predefined actions.

A conventional Python orchestrator coordinates the workflow. It is not a fifth agent.

## Current implementation status

| Phase | Scope | Status |
|---|---|---|
| Phase 1 | Observability, metrics collection and health monitoring | Implemented and tested |
| Phase 2 | Threshold, Z-Score, EWMA and Isolation Forest detection | Implemented and tested |
| Phase 3 | Four agents (`AnomalyDetector`, `Diagnostician`, `RunbookGenerator`, `ExecutorControl`), `DockerEvidenceCollector` for Agent 2 RCA, and per-agent Ollama enrichment (`OLLAMA_DIAGNOSTIC_ENABLED`, `OLLAMA_RUNBOOK_ENABLED`) | Implemented and tested |
| Phase 4 | Python orchestration (`SentinelOpsOrchestrator`), optional LangGraph workflow (`LangGraphOrchestrator`), SQLite persistence (`SQLiteStore`), and periodic monitoring (`MonitoringRunner`) | Implemented and tested |
| Phase 5 | Safety controls (`ActionRegistry`, `ApprovalGate`, `ExecutionEngine`, `PostExecutionVerifier`) and allowlisted Docker executors (`restart`, `start`, `stop`, `pause`, `unpause`, `scale_resources`) | Implemented and tested |
| Phase 6 | FastAPI backend (`src/sentinelops/api/`), metric history endpoint (`GET /api/v1/metrics/history`), and multi-page English operator console (`/`, `/approvals` Incidents view, `/diagnostics`, `/history`) | Implemented and tested |
| Phase 7 | End-to-end validation, deployment and final demonstration | Dry-run validated (WSL + Ollama) |

**Validation:** Last recorded run before PR #1 (`4bb28ca`, `233467a`): `ruff check src tests scripts/validate_pipeline.py`, `ruff format --check src tests scripts/validate_pipeline.py`, and `pytest -q` (499 passing tests). Re-run after installing the updated extras in WSL to refresh the count.

## Architecture overview

```mermaid
flowchart TB
    subgraph ENV[Simulated production environment]
        DEMO[OpenTelemetry Demo microservices]
        LOAD[Load generator]
        DEMO <--> LOAD
    end

    DEMO -->|OTLP telemetry| OTEL[OpenTelemetry Collector]
    OTEL -->|OTLP HTTP metrics| PROM[Prometheus]
    PROM --> GRAF[Grafana dashboards]

    subgraph CORE[SentinelIOps Python backend - implemented pipeline]
        PC[PrometheusClient]
        MC[MetricsCollector / HistoryCollector]
        MM[MetricsSnapshot models]
        HC[HealthEngine]
        DC[DockerHealthCollector]
        AD[AnomalyDetectionEngine]
        DET[Threshold / Z-Score / EWMA / Isolation Forest]
        ORCH[SentinelOpsOrchestrator]
        AGENTS[4 Agents + Optional Ollama Enricher]
        CTRL[ApprovalGate + ExecutionEngine + PostExecutionVerifier]
    end

    PROM --> PC --> MC --> MM
    PROM --> HC
    DOCKER[Docker Engine] --> DC --> HC
    MM --> AD
    DET --> AD
    AD --> ORCH
    HC --> ORCH
    ORCH --> AGENTS --> CTRL

    CTRL -. Docker executors .-> DOCKER
    API[FastAPI + Approval UI] --> ORCH
```

The dotted connection represents runtime interaction with the Docker Engine when `ALLOWED_REMEDIATION_CONTAINERS` is configured.

## Technology stack

| Area | Technologies |
|---|---|
| Development environment | Windows 11, WSL2, Ubuntu |
| Containers | Docker Desktop, Docker Compose |
| Demo environment | OpenTelemetry Demo |
| Telemetry | OpenTelemetry Collector, OTLP |
| Metrics storage/query | Prometheus, PromQL |
| Dashboards | Grafana |
| Backend language | Python 3.14.4 in the development environment |
| Configuration | Pydantic Settings, `.env` |
| Data models | Pydantic |
| HTTP client | HTTPX (asynchronous) |
| Docker integration | Docker SDK for Python |
| Machine learning | scikit-learn (Isolation Forest) |
| Testing | Pytest, pytest-asyncio, pytest-cov |
| Code quality | Ruff |

## Repository structure

```text
sentinelops-ai/
├── config/
│   └── detection_rules.toml
├── deploy/
│   └── docker-compose.otel.yaml
├── docs/
│   ├── phase-1-observability-health-monitoring.md
│   ├── phase-2-anomaly-detection.md
│   ├── phase-2-diagnostician.md
│   ├── phase-3-runbook-generation-llm.md
│   ├── phase-4-orchestration-persistence-monitoring.md
│   ├── phase-5-execution-safety-docker-remediation.md
│   ├── phase-6-api-operator-console.md
│   └── phase-7-validation-deployment.md
├── monitoring/
│   ├── grafana/provisioning/datasources/prometheus.yaml
│   ├── otel/otelcol-config-base.yaml
│   ├── otel/otelcol-config-sentinelops.yaml
│   └── prometheus/prometheus.yml
├── scripts/
│   ├── otel_stack.sh
│   ├── validate_agent1.py
│   ├── validate_agent2.py
│   └── validate_pipeline.py
├── src/sentinelops/
│   ├── agents/                 # AnomalyDetector, Diagnostician, RunbookGenerator, ExecutorControl, factory
│   ├── api/                    # FastAPI app, schemas, ui.py renderer, static/ (console.html, console.css, console.js)
│   ├── collectors/             # Prometheus client, metrics and history collectors
│   ├── core/                   # Settings, detection rules loader, SentinelOpsOrchestrator, LangGraphOrchestrator, SQLiteStore, MonitoringRunner
│   ├── diagnostics/            # Correlator, analyzer, confidence evaluator, DockerEvidenceCollector
│   ├── health/                 # Docker and Prometheus health engine
│   ├── llm/                    # Ollama client, prompts, retry, schemas, DiagnosticEnricher, RunbookEnricher
│   ├── ml/                     # Threshold, Z-Score, EWMA, Isolation Forest, engine
│   ├── models/                 # Typed Pydantic v2 models across all stages
│   └── remediation/            # RunbookCatalog, ActionRegistry, ExecutorRegistry, ApprovalGate, ExecutionEngine, PostExecutionVerifier
├── tests/
│   ├── agents/
│   ├── core/
│   ├── integration/
│   ├── llm/
│   └── unit/
├── .env.example
└── pyproject.toml
```

## Documentation

The project uses one main Markdown document per phase:

- [Phase 1 — Observability & Health Monitoring](docs/phase-1-observability-health-monitoring.md)
- [Phase 2 — Anomaly Detection](docs/phase-2-anomaly-detection.md)
- [Phase 2 — Diagnostician Agent](docs/phase-2-diagnostician.md)
- [Phase 3 — Runbook Generation & Optional LLM Enrichment](docs/phase-3-runbook-generation-llm.md)
- [Phase 4 — Orchestration, Optional LangGraph Workflow, SQLite Persistence & Periodic Monitoring](docs/phase-4-orchestration-persistence-monitoring.md)
- [Phase 5 — Execution Safety, Human Approval & Docker Remediation](docs/phase-5-execution-safety-docker-remediation.md)
- [Phase 6 — FastAPI Backend & Multi-Page Operator Console](docs/phase-6-api-operator-console.md)
- [Phase 7 — Validation & Deployment Guide](docs/phase-7-validation-deployment.md)

Each phase document explains its objectives, architecture, implementation, configuration, algorithms, tests, observed behavior and limitations.

## Prerequisites

The following tools are required for the current development setup:

- Python 3.12 or later (the implementation was tested with Python 3.14.4).
- Docker Desktop with WSL2 integration enabled.
- WSL2 Ubuntu.
- Git.
- The OpenTelemetry Demo repository.

## Python installation

From the SentinelIOps repository:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Install optional integrations as needed (`scikit-learn` is included in the base dependencies):

```bash
# Docker Engine integration
python -m pip install -e ".[docker]"

# Optional LangGraph workflow engine (ORCHESTRATOR_ENGINE=langgraph)
python -m pip install -e ".[langgraph]"
```

The `.env.example` file documents the application settings. Copy it to `.env` and adjust values for the local environment. Do not commit real secrets or machine-specific credentials.

## Start the monitoring environment

The OpenTelemetry Demo is maintained in a separate repository (`~/opentelemetry-demo`). To save disk and RAM during daily development, use the selective `dev` mode (6 core containers: `prometheus`, `otel-collector`, `frontend`, `checkout`, `cart`, `valkey-cart` instead of all 22):

```bash
# Lightweight development subset (recommended daily)
./scripts/otel_stack.sh dev

# Full OpenTelemetry Demo stack (for final demo / recording)
./scripts/otel_stack.sh demo

# Inspect running containers or Docker disk usage
./scripts/otel_stack.sh status
./scripts/otel_stack.sh disk
```

Or run `docker compose` manually from `~/opentelemetry-demo`:

```bash
cd ~/opentelemetry-demo

docker compose \
  -f compose.yaml \
  -f ~/sentinelops-ai/deploy/docker-compose.otel.yaml \
  up -d
```

Development endpoints observed during implementation:

| Service | URL |
|---|---|
| OpenTelemetry Demo frontend | http://localhost:8080 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |

The actual host ports depend on the Compose environment variables.

To keep only the 6 core containers auto-starting when Docker Desktop launches, set `--restart=no` on the remaining demo containers and `--restart=unless-stopped` on the core 6.

## Run the FastAPI backend and UI

```bash
uvicorn sentinelops.api.app:create_default_app --factory --host 0.0.0.0 --port 8000
```

Operator console routes:

- `http://localhost:8000/` — Overview (pipeline stepper, KPIs, sorted infrastructure health)
- `http://localhost:8000/approvals` — Incidents (incident list and detail view, approve/reject, retry failed actions, CPU/memory charts from `GET /api/v1/metrics/history`, light/dark themes, mobile layout)
- `http://localhost:8000/diagnostics` — Diagnostics & Runbooks (anomalies, RCA, evidence correlations, additional checks)
- `http://localhost:8000/history` — Run History (persisted SQLite runs)

Configure `ALLOWED_REMEDIATION_CONTAINERS`, `MONITORED_CONTAINERS`, and `AUTHORIZED_APPROVERS` in `.env` before approving `LIVE` container actions (fail-closed by default).

### Orchestrator engine configuration

The classic Python orchestrator is the default. To run the four agents as a LangGraph state graph (which re-observes once when a diagnosis is weak, keeping the first findings unless the second look explains more):

```env
ORCHESTRATOR_ENGINE=classic       # classic or langgraph (requires pip install -e ".[langgraph]")
REOBSERVE_DELAY_SECONDS=15
```

### Ollama LLM configuration

Agents 1 and 4 stay strictly deterministic (no LLM). Agents 2 and 3 can be enabled independently:

```env
OLLAMA_ENABLED=true
OLLAMA_BASE_URL=http://172.25.160.1:11434
OLLAMA_MODEL=qwen3.5:2b
OLLAMA_DIAGNOSTIC_ENABLED=false   # Agent 2 RCA (metrics, health, bounded Docker state/logs)
OLLAMA_RUNBOOK_ENABLED=true       # Agent 3 runbook step explanations
```

## End-to-end validation script (WSL / Docker)

```bash
# Safe dry-run against local Prometheus & Docker
python scripts/validate_pipeline.py --url http://localhost:9090

# Controlled LIVE validation on an allowlisted container
python scripts/validate_pipeline.py --mode live --allow-container checkout --approver oncall@sentinelops --approve-awaiting
```

## Run quality checks and tests

```bash
ruff check src tests scripts/validate_pipeline.py
ruff format --check src tests scripts/validate_pipeline.py
pytest -q
```

## Safety and design principles

- AI components must not execute arbitrary shell commands.
- Docker actions must be constrained by an explicit allowlist.
- A human approval step is mandatory before remediation actions that change system state.
- Docker socket access is highly privileged; a read-only socket mount does not make Docker API access harmless.
- Health states must distinguish `healthy`, `degraded`, `unhealthy` and `unknown`. A running container without a healthcheck is not automatically healthy.
- Documentation must distinguish implemented capabilities from planned capabilities and known limitations.

## License and attribution

The monitoring environment uses the upstream OpenTelemetry Demo. Consult that project's repository and license for its source code and assets. The SentinelIOps-specific source code and documentation should carry the license selected by the project maintainers; no license is asserted here.
