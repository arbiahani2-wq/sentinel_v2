# Phase 4 — Orchestration, SQLite Persistence & Periodic Monitoring

**Project:** SentinelIOps — Intelligent Observability and Supervised AIOps Remediation Platform  
**Status:** Implemented and tested  
**Scope:** End-to-end Python pipeline coordination (`SentinelOpsOrchestrator`), optional LangGraph state graph (`LangGraphOrchestrator`), SQLite persistence (`SQLiteStore`), and periodic non-overlapping background monitoring (`MonitoringRunner`).

---

## 1. Overview

Phase 4 connects the four agents into a single deterministic workflow, persists pipeline runs and runbooks across restarts, and adds an asynchronous monitoring loop.

The orchestrator is conventional Python code — not a fifth AI agent.

## 2. Pipeline Orchestrator

**File:** `src/sentinelops/core/orchestrator.py`

`SentinelOpsOrchestrator` coordinates the four stages in strict sequence:

```mermaid
flowchart LR
    A1[1. AnomalyDetectorAgent] --> A2[2. DiagnosticianAgent]
    A2 --> A3[3. RunbookGeneratorAgent]
    A3 --> A4[4. ExecutorControlAgent]
```

### 2.1 Execution Modes

- **`run(window_seconds, step_seconds, mode=ExecutionMode.DRY_RUN, execution_id=None)`**: Executes Agents 1 → 2 → 3 and, when `ExecutorControlAgent` is configured and runbooks exist, runs Agent 4 in `DRY_RUN` or `LIVE` mode.
- **`resume_execution(runbook, mode=ExecutionMode.LIVE, execution_id=None, approval_decisions=...)`**: Re-runs Agent 4 on an existing persisted runbook after a human approval or rejection decision, keeping the same `execution_id` so `intent_fingerprint` validation succeeds.

### 2.2 Pipeline Status Resolution

`_resolve_pipeline_status` derives the overall `PipelineReport.status` (`success`, `degraded`, `partial`, or `failed`) from the statuses of the four stages, handling both degraded telemetry and pending/rejected human approvals cleanly.

### 2.3 Optional LangGraph Engine (`LangGraphOrchestrator`)

**File:** `src/sentinelops/core/langgraph_orchestrator.py`

When `ORCHESTRATOR_ENGINE=langgraph` is set (requires the optional `langgraph>=1.3,<2` extra via `pip install -e ".[langgraph]"`), `create_sentinelops_orchestrator` and `create_docker_remediation_orchestrator` lazily import and instantiate `LangGraphOrchestrator` (subclass of `SentinelOpsOrchestrator`). Default remains `classic`.

```mermaid
flowchart LR
    START --> detect
    START -->|resume=True| execute
    detect --> diagnose
    diagnose -->|weak & observations < 2| wait
    wait --> detect
    diagnose --> plan
    plan --> execute
    execute --> END
```

- **Weak-diagnosis re-observation:** `is_weak_diagnosis` returns `True` when `diagnostic_status == "inconclusive"` or when hypotheses exist and all have `confidence == "low"`. In that case, the graph waits `REOBSERVE_DELAY_SECONDS` (default `15.0`) and runs `detect` → `diagnose` a second time (`max_observations=2`).
- **Preserving first findings:** A second observation replaces the first only when `diagnostic_status == "findings"` and the diagnosis is no longer weak; a failed second look never erases the initial findings.
- **Unchanged human approval:** `resume_execution(...)` re-enters the compiled graph directly at the `execute` node (`resume=True`), keeping the same `execution_id` and approval flow.

## 3. SQLite Persistence (`SQLiteStore`)

**File:** `src/sentinelops/core/storage.py`

`SQLiteStore` uses Python's standard-library `sqlite3` in WAL mode (`journal_mode=WAL`) to persist:

- **`pipeline_reports`**: Full `PipelineReport` snapshots indexed by `started_at`.
- **`runbooks`**: Individual `RunbookReport` records indexed by `runbook_id` and `pipeline_run_id` so `POST /api/v1/runbooks/{runbook_id}/decision` can look up and update any runbook directly.
- **`consumed_approvals`**: Anti-replay store implementing `ConsumedApprovalStore`, ensuring approved or rejected decisions cannot be replayed after a server restart.

Because models such as `ContainerMetrics` define `@computed_field` alongside `extra="forbid"`, `SQLiteStore` serializes Pydantic models with `model_dump_json(exclude_computed_fields=True)` so round-trip deserialization remains exact.

## 4. Periodic Monitoring (`MonitoringRunner`)

**File:** `src/sentinelops/core/monitor.py`

`MonitoringRunner` drives `SentinelOpsOrchestrator` on a configurable interval (`MONITOR_INTERVAL_SECONDS`, default `60.0`):

- Uses an `asyncio.Lock` so overlapping ticks never run concurrently (`run_once` executes one cycle cleanly).
- Offloads blocking SQLite writes via `asyncio.to_thread(...)`.
- Supports live `start()` and graceful `stop()` from the API and operator console, tracking `running`, `run_count`, `last_run_at`, and `last_error`.
