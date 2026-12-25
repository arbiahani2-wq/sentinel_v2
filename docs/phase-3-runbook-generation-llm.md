# Phase 3 — Runbook Generation & Optional LLM Enrichment

**Project:** SentinelIOps — Intelligent Observability and Supervised AIOps Remediation Platform  
**Status:** Implemented and tested  
**Scope:** Deterministic runbook generation (`RunbookGeneratorAgent`, `RunbookCatalog`), contextual remediation step filtering, and independent optional Ollama enrichment for Agent 2 (`DiagnosticEnricher` + `DockerEvidenceCollector`) and Agent 3 (`RunbookEnricher`).

---

## 1. Overview

Phase 3 covers two complementary capabilities:

1. **Deterministic Runbook Generation (Agent 3 — `RunbookGeneratorAgent`)** converts each `IncidentHypothesis` from Agent 2 into a structured `RunbookReport` using `RunbookCatalog` templates and `ActionRegistry` validation.
2. **Optional Local LLM Enrichment (`src/sentinelops/llm/`)** uses Ollama (`qwen3.5:2b` by default) to add human-readable explanations and evidence-grounded Root Cause Analysis without altering deterministic decisions, risk levels, or action references.

Agents 1 and 4 never use an LLM. Agents 2 and 3 have independent feature flags so latency and behavior stay predictable.

## 2. Deterministic Runbook Generation

**Files:** `src/sentinelops/agents/runbook_generator.py`, `src/sentinelops/remediation/runbook_catalog.py`

### 2.1 Workflow

```mermaid
flowchart TD
    A[DiagnosticReport from Agent 2] --> B{Any hypotheses?}
    B -->|No| C[Return empty runbooks list]
    B -->|Yes| D[Lookup template in RunbookCatalog]
    D --> E[Filter contextual steps by container state]
    E --> F[Validate action_ref against ActionRegistry]
    F --> G[Build RunbookReport]
    G --> H{OLLAMA_ENABLED and OLLAMA_RUNBOOK_ENABLED?}
    H -->|Yes| I[RunbookEnricher batch call]
    H -->|No| J[Keep deterministic runbooks]
    I --> K[Attach validated step_explanations or fallback]
```

### 2.2 Catalog Templates and Contextual Filtering

`RunbookCatalog` maps hypothesis codes (`MEMORY_PRESSURE`, `CPU_PRESSURE`, `CONTAINER_HEALTH_DEGRADATION`) to `RunbookStepTemplate` entries. When `include_remediation_steps=True`, templates include allowlisted remediation and rollback steps (`action_ref` + `requires_human_approval=True`).

For `CONTAINER_HEALTH_DEGRADATION`, `_filter_contextual_steps` in `RunbookGeneratorAgent` inspects `hypothesis.evidence[*].details["docker_status"]` so operators only see valid actions for the container's current state:

- When `docker_status == "running"`, `docker.container.start` is excluded.
- When `docker_status` is `exited`, `dead`, or `created`, `docker.container.restart` and `docker.container.stop` are excluded.

### 2.3 Safety Guardrails

- `RunbookGeneratorAgent` checks every `action_ref` against `ActionRegistry`. Unknown actions raise blockers or mark the runbook blocked rather than proposing unregistered operations.
- `RunbookEnricher` cannot add steps, remove steps, change `action_ref`, change `risk_level`, or alter `human_approval_required`.

## 3. Optional Ollama LLM Integration

**Files:** `src/sentinelops/llm/client.py`, `src/sentinelops/llm/prompts.py`, `src/sentinelops/llm/schemas.py`, `src/sentinelops/llm/retry.py`, `src/sentinelops/llm/runbook_enricher.py`, `src/sentinelops/llm/diagnostic_enricher.py`

### 3.1 Independent Feature Flags

Configured in `src/sentinelops/core/config.py` (`Settings`) and wired in `src/sentinelops/agents/factory.py` via `_create_ollama_client_from_settings(*, feature_flag: str)`:

| Setting | Default | Effect |
|---|---|---|
| `OLLAMA_ENABLED` | `false` | Master switch for all Ollama calls |
| `OLLAMA_RUNBOOK_ENABLED` | `true` | Enables `RunbookEnricher` in Agent 3 when `OLLAMA_ENABLED=true` |
| `OLLAMA_DIAGNOSTIC_ENABLED` | `false` | Enables `DiagnosticEnricher` in Agent 2 when `OLLAMA_ENABLED=true` |
| `OLLAMA_BASE_URL` | `http://172.25.160.1:11434` | Ollama endpoint (WSL2 host gateway default) |
| `OLLAMA_MODEL` | `qwen3.5:2b` | Local model identifier |
| `OLLAMA_TIMEOUT_SECONDS` | `90.0` | HTTP request timeout for Ollama calls |
| `OLLAMA_NUM_PREDICT` | `1000` | Maximum generated tokens per Ollama call |

### 3.2 Agent 2 Evidence-Based RCA (`DiagnosticEnricher` + `DockerEvidenceCollector`)

**Files:** `src/sentinelops/diagnostics/evidence_collector.py`, `src/sentinelops/models/enrichment.py`

When `OLLAMA_DIAGNOSTIC_ENABLED=true`, `create_docker_remediation_orchestrator` attaches `DockerEvidenceCollector` to `DiagnosticEnricher`:

- `DockerEvidenceCollector.collect_for_report` collects read-only container state (`docker_status`, `exit_code`, `oom_killed`, `restart_count`, `state_error`, `finished_at`) and bounded log tails (`log_tail_lines=25`, `max_line_chars=200`) for `container:<name>` resources.
- Missing containers or log-read errors are captured inline (`error` / `log_error`) without failing diagnosis.
- `DiagnosticEnrichment` validates `summary`, `hypothesis_explanations`, and optional RCA fields (`root_cause_analysis`, `evidence_correlations`, `additional_checks`) against strict Pydantic schemas (`extra="forbid"`).

### 3.3 Retry and Fallback

Both `RunbookEnricher` and `DiagnosticEnricher` use `RetryPolicy` and JSON schema structured output (`response_format`). If Ollama times out, returns invalid JSON, or returns mismatched UUIDs/step IDs, enrichment falls back cleanly (`fallback` status with `enrichment_error`) while preserving the deterministic report.
