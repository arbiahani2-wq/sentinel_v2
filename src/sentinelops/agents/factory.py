from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Protocol

from sentinelops.agents.anomaly_detector import AnomalyDetectorAgent
from sentinelops.agents.diagnostician import (
    DiagnosticEnricherProtocol,
    DiagnosticianAgent,
    HealthProvider,
)
from sentinelops.agents.executor_control import ExecutorControlAgent
from sentinelops.agents.runbook_generator import (
    RunbookEnricherProtocol,
    RunbookGeneratorAgent,
)
from sentinelops.collectors.history import PrometheusHistoryCollector
from sentinelops.collectors.metrics import MetricsCollector, PrometheusQueryClient
from sentinelops.core.config import get_settings
from sentinelops.core.orchestrator import SentinelOpsOrchestrator
from sentinelops.core.rules_loader import DetectionRulesLoader
from sentinelops.diagnostics.evidence_collector import DockerEvidenceCollector
from sentinelops.health.docker import DockerClient as DockerHealthClient
from sentinelops.health.docker import DockerHealthCollector
from sentinelops.health.engine import HealthEngine
from sentinelops.llm import DiagnosticEnricher, OllamaClient, RunbookEnricher
from sentinelops.ml.engine import AnomalyDetectionEngine, MetricHistory
from sentinelops.remediation.action_registry import ActionRegistry
from sentinelops.remediation.approval_gate import ApprovalGate
from sentinelops.remediation.docker_executor import (
    DockerClientProtocol as DockerRemediationClient,
)
from sentinelops.remediation.docker_executor import (
    create_docker_action_registry,
    create_docker_executors,
)
from sentinelops.remediation.execution_engine import ExecutionEngine
from sentinelops.remediation.executor_registry import (
    ActionExecutor,
    ExecutorRegistry,
)
from sentinelops.remediation.post_execution_verifier import (
    PostExecutionVerifier,
)
from sentinelops.remediation.runbook_catalog import RunbookCatalog


def create_anomaly_detector_agent(
    prometheus_client: PrometheusQueryClient,
    *,
    rules_path: str | Path | None = None,
    history: MetricHistory | None = None,
    use_prometheus_history: bool = False,
    history_window_seconds: int = 3600,
    history_step_seconds: int = 60,
) -> AnomalyDetectorAgent:
    """Build an Anomaly Detector agent with validated rules and optional history."""

    if history is not None and use_prometheus_history:
        raise ValueError("Provide either static history or Prometheus history, not both.")

    rules = DetectionRulesLoader(rules_path).load()

    engine = AnomalyDetectionEngine(
        threshold_rules=rules.threshold_rules,
        zscore_rules=rules.zscore_rules,
        ewma_rules=rules.ewma_rules,
        isolation_forest_rules=rules.isolation_forest_rules,
    )

    collector = MetricsCollector(prometheus_client)

    history_provider = None
    if use_prometheus_history:
        history_provider = PrometheusHistoryCollector(
            prometheus_client,
            window_seconds=history_window_seconds,
            step_seconds=history_step_seconds,
        )

    return AnomalyDetectorAgent(
        metrics_collector=collector,
        detection_engine=engine,
        history=history,
        history_provider=history_provider,
    )


def _create_ollama_client_from_settings(
    *,
    feature_flag: str,
) -> OllamaClient | None:
    """Create an OllamaClient when global and per-agent LLM flags are enabled."""

    settings = get_settings()
    if not settings.ollama_enabled or not getattr(settings, feature_flag):
        return None

    return OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ollama_timeout_seconds,
        num_predict=settings.ollama_num_predict,
    )


def create_diagnostician_agent(
    *,
    health_provider: HealthProvider | None = None,
    enricher: DiagnosticEnricherProtocol | None = None,
) -> DiagnosticianAgent:
    """Build a Diagnostician agent with optional health and LLM enrichment."""

    if enricher is None:
        client = _create_ollama_client_from_settings(
            feature_flag="ollama_diagnostic_enabled",
        )
        if client is not None:
            enricher = DiagnosticEnricher(client)

    return DiagnosticianAgent(
        health_provider=health_provider,
        enricher=enricher,
    )


def create_runbook_generator_agent(
    *,
    catalog: RunbookCatalog | None = None,
    enricher: RunbookEnricherProtocol | None = None,
    action_registry: ActionRegistry | None = None,
) -> RunbookGeneratorAgent:
    """Build a Runbook Generator with optional LLM enrichment."""

    if enricher is None:
        client = _create_ollama_client_from_settings(
            feature_flag="ollama_runbook_enabled",
        )
        if client is not None:
            enricher = RunbookEnricher(client)

    return RunbookGeneratorAgent(
        catalog=catalog,
        enricher=enricher,
        action_registry=action_registry,
    )


def create_executor_control_agent(
    *,
    action_registry: ActionRegistry,
    executors: Mapping[str, ActionExecutor] | None = None,
    approval_gate: ApprovalGate | None = None,
    health_provider: HealthProvider | None = None,
) -> ExecutorControlAgent:
    """Build Executor-Control with explicit execution dependencies."""

    executor_registry = ExecutorRegistry(action_registry)

    for action_ref, executor in (executors or {}).items():
        executor_registry.register(action_ref, executor)

    execution_engine = ExecutionEngine(
        action_registry=action_registry,
        executor_registry=executor_registry,
        approval_gate=approval_gate,
    )

    verifier = PostExecutionVerifier(health_provider) if health_provider is not None else None

    return ExecutorControlAgent(
        execution_engine=execution_engine,
        verifier=verifier,
    )


def create_sentinelops_orchestrator(
    prometheus_client: PrometheusQueryClient,
    *,
    rules_path: str | Path | None = None,
    history: MetricHistory | None = None,
    use_prometheus_history: bool = False,
    history_window_seconds: int = 3600,
    history_step_seconds: int = 60,
    health_provider: HealthProvider | None = None,
    diagnostic_enricher: DiagnosticEnricherProtocol | None = None,
    catalog: RunbookCatalog | None = None,
    enricher: RunbookEnricherProtocol | None = None,
    action_registry: ActionRegistry | None = None,
    enable_executor_control: bool = False,
    executors: Mapping[str, ActionExecutor] | None = None,
    approval_gate: ApprovalGate | None = None,
    verification_health_provider: HealthProvider | None = None,
    engine: str = "classic",
    reobserve_delay_seconds: float = 15.0,
) -> SentinelOpsOrchestrator:
    """Build the complete SentinelOps deterministic pipeline."""

    shared_action_registry = action_registry if action_registry is not None else ActionRegistry()

    if not enable_executor_control and any(
        dependency is not None
        for dependency in (
            executors,
            approval_gate,
            verification_health_provider,
        )
    ):
        raise ValueError("Executor-Control dependencies require enable_executor_control=True.")

    executor_control_agent = None

    if enable_executor_control:
        executor_control_agent = create_executor_control_agent(
            action_registry=shared_action_registry,
            executors=executors,
            approval_gate=approval_gate,
            health_provider=verification_health_provider,
        )

    anomaly_detector = create_anomaly_detector_agent(
        prometheus_client,
        rules_path=rules_path,
        history=history,
        use_prometheus_history=use_prometheus_history,
        history_window_seconds=history_window_seconds,
        history_step_seconds=history_step_seconds,
    )

    diagnostician = create_diagnostician_agent(
        health_provider=health_provider,
        enricher=diagnostic_enricher,
    )

    runbook_generator = create_runbook_generator_agent(
        catalog=catalog,
        enricher=enricher,
        action_registry=shared_action_registry,
    )

    agents = {
        "anomaly_detector": anomaly_detector,
        "diagnostician": diagnostician,
        "runbook_generator": runbook_generator,
        "executor_control_agent": executor_control_agent,
    }

    if engine == "classic":
        return SentinelOpsOrchestrator(**agents)
    if engine != "langgraph":
        raise ValueError(f"Unknown orchestrator engine: {engine!r}.")

    # Imported here so that LangGraph stays an optional dependency.
    from sentinelops.core.langgraph_orchestrator import LangGraphOrchestrator

    return LangGraphOrchestrator(**agents, reobserve_delay_seconds=reobserve_delay_seconds)


class DockerRuntimeClient(
    DockerHealthClient,
    DockerRemediationClient,
    Protocol,
):
    """Combined Docker client interface for health collection and restarts."""


class PrometheusRuntimeClient(PrometheusQueryClient, Protocol):
    """Combined Prometheus client interface for metrics and health checks."""

    async def query(self, expression: str) -> dict[str, Any]: ...


def create_docker_remediation_orchestrator(
    prometheus_client: PrometheusRuntimeClient,
    docker_client: DockerRuntimeClient,
    *,
    allowed_containers: Iterable[str],
    approval_gate: ApprovalGate,
    monitored_containers: Iterable[str] | None = None,
    rules_path: str | Path | None = None,
    history: MetricHistory | None = None,
    use_prometheus_history: bool = False,
    history_window_seconds: int = 3600,
    history_step_seconds: int = 60,
    diagnostic_enricher: DiagnosticEnricherProtocol | None = None,
    enricher: RunbookEnricherProtocol | None = None,
    restart_timeout_seconds: int = 10,
    engine: str = "classic",
    reobserve_delay_seconds: float = 15.0,
) -> SentinelOpsOrchestrator:
    """Build an orchestrator wired with allowlisted Docker remediation and verification."""

    health_engine = HealthEngine(
        prometheus_client,
        docker_collector=DockerHealthCollector(
            docker_client,
            monitored_containers=monitored_containers,
        ),
    )
    action_registry = create_docker_action_registry()
    executors = create_docker_executors(
        docker_client,
        allowed_containers=allowed_containers,
        timeout_seconds=restart_timeout_seconds,
    )

    if diagnostic_enricher is None:
        diag_client = _create_ollama_client_from_settings(
            feature_flag="ollama_diagnostic_enabled",
        )
        if diag_client is not None:
            diagnostic_enricher = DiagnosticEnricher(
                diag_client,
                evidence_provider=DockerEvidenceCollector(docker_client),
            )

    return create_sentinelops_orchestrator(
        prometheus_client=prometheus_client,
        rules_path=rules_path,
        history=history,
        use_prometheus_history=use_prometheus_history,
        history_window_seconds=history_window_seconds,
        history_step_seconds=history_step_seconds,
        health_provider=health_engine,
        diagnostic_enricher=diagnostic_enricher,
        catalog=RunbookCatalog(include_remediation_steps=True),
        enricher=enricher,
        action_registry=action_registry,
        enable_executor_control=True,
        executors=executors,
        approval_gate=approval_gate,
        verification_health_provider=health_engine,
        engine=engine,
        reobserve_delay_seconds=reobserve_delay_seconds,
    )
