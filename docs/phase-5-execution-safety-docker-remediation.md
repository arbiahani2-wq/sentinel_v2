# Phase 5 — Execution Safety, Human Approval & Docker Remediation

**Project:** SentinelIOps — Intelligent Observability and Supervised AIOps Remediation Platform  
**Status:** Implemented and tested  
**Scope:** Deterministic safety gates (`ActionRegistry`, `ExecutorRegistry`, `ApprovalGate`), controlled execution (`ExecutionEngine`), post-execution verification (`PostExecutionVerifier`), allowlisted Docker actions (`docker_executor.py`), and `ExecutorControlAgent`.

---

## 1. Overview

Agent 4 (`ExecutorControlAgent`) is strictly deterministic — it never uses an LLM and never runs arbitrary shell commands. Every state-changing action must pass:

1. Registration in `ActionRegistry` and `ExecutorRegistry`.
2. Explicit container allowlist check (`ALLOWED_REMEDIATION_CONTAINERS`, fail-closed when empty).
3. Cryptographic `intent_fingerprint` binding + `ApprovalGate` authorization and anti-replay checks (`LIVE` mode).
4. Post-execution health verification (`PostExecutionVerifier`).

## 2. Safety & Approval Architecture

```mermaid
flowchart TD
    A[RunbookStep with action_ref] --> B{ExecutionMode}
    B -->|DRY_RUN| C[Check ActionRegistry + ExecutorRegistry]
    C --> D[Return dry_run result, no Docker mutation]
    B -->|LIVE| E[ApprovalGate.authorize]
    E -->|Missing| F[awaiting_approval]
    E -->|Rejected| G[approval_rejected]
    E -->|Approved + Valid| H[Consume approval in ConsumedApprovalStore]
    H --> I[Docker Executor on allowlisted container]
    I --> J[PostExecutionVerifier.verify]
```

### 2.1 `ActionRegistry` and `ExecutorRegistry`

**Files:** `src/sentinelops/remediation/action_registry.py`, `src/sentinelops/remediation/executor_registry.py`

- `ActionRegistry` defines the trusted catalog of `ActionDefinition` entries (`action_ref`, `description`).
- `ExecutorRegistry` binds each `action_ref` to a concrete `ActionExecutor`. Unregistered actions are rejected before any execution attempt.

### 2.2 `ApprovalGate` and Anti-Replay

**File:** `src/sentinelops/remediation/approval_gate.py`

`ApprovalGate` enforces strict human-in-the-loop guarantees on `LIVE` actions:

- **`ApprovalRequiredError`**: No decision supplied for the `(runbook_id, step_id)` pair.
- **`ApprovalRejectedError`**: Operator explicitly rejected the step (`outcome="rejected"`).
- **`ApproverNotAuthorizedError`**: `decided_by` is not accepted by `ApproverAuthorizer` (e.g. `SetApproverAuthorizer` against `AUTHORIZED_APPROVERS`).
- **`ApprovalIntentMismatchError`**: Decision `execution_id` or `intent_fingerprint` does not match the current `ExecutionRequest` (prevents tampering or stale approvals).
- **`ApprovalExpiredError`**: Decision expired past `expires_at`.
- **`ApprovalReplayError`**: Decision was already consumed in `ConsumedApprovalStore` (`InMemoryConsumedApprovalStore` or persistent `SQLiteStore`).

### 2.3 `ExecutionEngine` and `PostExecutionVerifier`

**Files:** `src/sentinelops/remediation/execution_engine.py`, `src/sentinelops/remediation/post_execution_verifier.py`, `src/sentinelops/agents/executor_control.py`

- `ExecutionEngine` evaluates each step in `DRY_RUN` or `LIVE` mode, binds `affected_resources` into `ExecutionRequest`, and records structured `StepExecutionResult` outcomes.
- `PostExecutionVerifier` collects a fresh `HealthSnapshot` after execution and captures `verification_now = self._clock()` after collection so real-clock latency does not fail snapshot freshness checks.

## 3. Allowlisted Docker Remediation Actions

**File:** `src/sentinelops/remediation/docker_executor.py`

Six bounded Docker actions are registered by `create_docker_action_registry()` and `create_docker_executors(...)`:

| `action_ref` | Executor | Behavior |
|---|---|---|
| `docker.container.restart` | `DockerContainerRestartExecutor` | Restarts an allowlisted container with configured timeout |
| `docker.container.start` | `DockerContainerLifecycleExecutor` | Starts an allowlisted stopped container |
| `docker.container.stop` | `DockerContainerLifecycleExecutor` | Stops an allowlisted container (rollback/isolation) |
| `docker.container.pause` | `DockerContainerLifecycleExecutor` | Pauses an allowlisted container |
| `docker.container.unpause` | `DockerContainerLifecycleExecutor` | Unpauses an allowlisted container (rollback) |
| `docker.container.scale_resources` | `DockerContainerScaleResourcesExecutor` | Updates CPU/memory limits within hard safety caps |

Every executor validates target container names against `allowed_containers` (fail-closed if empty) and rejects requests targeting multiple or unapproved containers.
