from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from sentinelops.agents.diagnostician import DiagnosticianAgent
from sentinelops.agents.executor_control import ExecutorControlAgent
from sentinelops.agents.factory import create_docker_remediation_orchestrator
from sentinelops.agents.runbook_generator import RunbookGeneratorAgent
from sentinelops.core.orchestrator import SentinelOpsOrchestrator
from sentinelops.models.agent import AnomalyDetectionReport
from sentinelops.models.anomaly import (
    Anomaly,
    AnomalySeverity,
    DetectionMethod,
    ResourceType,
)
from sentinelops.models.execution import (
    ApprovalDecision,
    ApprovalOutcome,
    ExecutionMode,
    ExecutionReport,
    ExecutionStatus,
    StepExecutionStatus,
)
from sentinelops.models.executor_control import ExecutorControlReport
from sentinelops.models.health import (
    HealthCheck,
    HealthSnapshot,
    HealthStatus,
)
from sentinelops.models.metrics import (
    ContainerMetrics,
    MetricsSnapshot,
)
from sentinelops.models.pipeline import (
    PipelineReport,
    PipelineStage,
    PipelineStatus,
)
from sentinelops.models.runbook import RunbookStep, RunbookStepType
from sentinelops.models.verification import VerificationReportStatus
from sentinelops.remediation.action_registry import (
    ActionDefinition,
    ActionRegistry,
)
from sentinelops.remediation.approval_gate import ApprovalGate
from sentinelops.remediation.execution_engine import ExecutionEngine
from sentinelops.remediation.executor_registry import (
    ExecutorOutcome,
    ExecutorRegistry,
)
from sentinelops.remediation.post_execution_verifier import (
    PostExecutionVerifier,
)
from sentinelops.remediation.runbook_catalog import RunbookCatalog


def build_anomaly_report(
    include_anomalies: bool = True,
    execution_status: str = "success",
) -> AnomalyDetectionReport:
    """Create a synthetic but valid Agent 1 report."""

    now = datetime.now(UTC)
    anomalies = []

    if include_anomalies:
        anomalies = [
            Anomaly(
                resource_type=ResourceType.CONTAINER,
                resource_name="checkout",
                metric_name="memory_utilization_ratio",
                observed_value=0.95,
                expected_value=0.75,
                threshold_value=0.90,
                detection_method=DetectionMethod.THRESHOLD,
                severity=AnomalySeverity.HIGH,
                message="Memory utilization exceeded 90%.",
            ),
            Anomaly(
                resource_type=ResourceType.CONTAINER,
                resource_name="checkout",
                metric_name="cpu_utilization_percent",
                observed_value=92.0,
                expected_value=70.0,
                threshold_value=85.0,
                detection_method=DetectionMethod.THRESHOLD,
                severity=AnomalySeverity.HIGH,
                message="CPU utilization exceeded 85%.",
            ),
        ]

    return AnomalyDetectionReport(
        execution_status=execution_status,
        started_at=now,
        completed_at=now,
        duration_ms=10.0,
        metrics_snapshot=MetricsSnapshot(
            containers={
                "checkout": ContainerMetrics(
                    cpu_utilization_percent=92.0,
                    memory_usage_bytes=950_000_000,
                    memory_limit_bytes=1_000_000_000,
                )
            }
        ),
        anomalies=anomalies,
    )


class StaticAnomalyDetector:
    """Test double providing a predefined Agent 1 report."""

    def __init__(self, report: AnomalyDetectionReport) -> None:
        self.report = report
        self.call_count = 0

    async def run(self) -> AnomalyDetectionReport:
        self.call_count += 1
        return self.report


class FailingAnomalyDetector:
    """Test double simulating an Agent 1 failure."""

    async def run(self) -> AnomalyDetectionReport:
        raise RuntimeError("Synthetic metrics collection failure.")


class FailingRunbookGenerator:
    """Test double simulating an Agent 3 failure."""

    def run(self, diagnostic_report):
        raise RuntimeError("Synthetic runbook generation failure.")


@pytest.mark.asyncio
async def test_orchestrator_executes_three_agents():
    anomaly_report = build_anomaly_report()

    detector = StaticAnomalyDetector(anomaly_report)

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.SUCCESS
    assert detector.call_count == 1

    assert result.anomaly_report is not None
    assert result.diagnostic_report is not None

    assert result.diagnostic_report.diagnostic_status == "findings"
    assert len(result.runbooks) == 2

    assert result.duration_ms >= 0

    # Verify execution lineage.
    for runbook in result.runbooks:
        assert runbook.source_detection_run_id == result.anomaly_report.run_id
        assert runbook.source_diagnostic_run_id == result.diagnostic_report.run_id


@pytest.mark.asyncio
async def test_orchestrator_handles_no_anomalies():
    detector = StaticAnomalyDetector(build_anomaly_report(include_anomalies=False))

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.SUCCESS
    assert result.diagnostic_report is not None
    assert result.diagnostic_report.diagnostic_status == "no_anomalies"
    assert result.runbooks == []


@pytest.mark.asyncio
async def test_orchestrator_propagates_degraded_status():
    detector = StaticAnomalyDetector(build_anomaly_report(execution_status="degraded"))

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.DEGRADED
    assert result.diagnostic_report is not None
    assert len(result.runbooks) == 2

    for runbook in result.runbooks:
        assert runbook.status.value == "blocked"


@pytest.mark.asyncio
async def test_orchestrator_preserves_failure_stage():
    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=FailingAnomalyDetector(),
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.FAILED
    assert result.failed_stage == PipelineStage.ANOMALY_DETECTION
    assert "Synthetic metrics collection failure" in result.error
    assert result.anomaly_report is None
    assert result.diagnostic_report is None


@pytest.mark.asyncio
async def test_orchestrator_preserves_partial_results_on_agent_3_failure():
    anomaly_report = build_anomaly_report()
    detector = StaticAnomalyDetector(anomaly_report)

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=FailingRunbookGenerator(),
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.FAILED
    assert result.failed_stage == PipelineStage.RUNBOOK_GENERATION

    # Results from the completed agents must remain available.
    assert result.anomaly_report is not None
    assert result.diagnostic_report is not None
    assert result.runbooks == []
    assert result.error is not None


async def build_pipeline_with_runbooks():
    """Build a valid pipeline containing generated runbooks."""

    detector = StaticAnomalyDetector(build_anomaly_report())

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
    )

    pipeline = await orchestrator.run()

    assert pipeline.runbooks
    return pipeline


def attach_executor_control_report(pipeline, runbook_ids):
    """Attach a valid execution report to an existing pipeline."""

    now = datetime.now(UTC)

    execution = ExecutionReport(
        mode=ExecutionMode.DRY_RUN,
        status=ExecutionStatus.DRY_RUN,
        runbook_ids=runbook_ids,
        started_at=now,
        completed_at=now,
        duration_ms=10.0,
    )

    control_report = ExecutorControlReport(
        execution_report=execution,
    )

    payload = pipeline.model_dump(mode="python", exclude_computed_fields=True)
    payload["executor_control_report"] = control_report

    return PipelineReport.model_validate(payload)


@pytest.mark.asyncio
async def test_pipeline_accepts_matching_executor_control_report():
    pipeline = await build_pipeline_with_runbooks()

    runbook_ids = [runbook.runbook_id for runbook in pipeline.runbooks]

    result = attach_executor_control_report(
        pipeline,
        runbook_ids,
    )

    assert result.executor_control_report is not None

    assert set(result.executor_control_report.execution_report.runbook_ids) == set(runbook_ids)


@pytest.mark.asyncio
async def test_pipeline_rejects_foreign_runbook_reference():
    pipeline = await build_pipeline_with_runbooks()

    with pytest.raises(
        ValidationError,
        match="runbooks outside",
    ):
        attach_executor_control_report(
            pipeline,
            [uuid4()],
        )


@pytest.mark.asyncio
async def test_pipeline_rejects_incomplete_runbook_references():
    pipeline = await build_pipeline_with_runbooks()

    incomplete_ids = [
        pipeline.runbooks[0].runbook_id,
    ]

    with pytest.raises(
        ValidationError,
        match="runbooks outside",
    ):
        attach_executor_control_report(
            pipeline,
            incomplete_ids,
        )


class RecordingExecutorControlAgent:
    """Test double recording Agent 4 calls."""

    def __init__(self, error=None):
        self.error = error
        self.calls = []

    async def run(self, runbooks, *, mode, approvals):
        self.calls.append(
            {
                "runbooks": runbooks,
                "mode": mode,
                "approvals": approvals,
            }
        )

        if self.error is not None:
            raise self.error

        now = datetime.now(UTC)

        execution = ExecutionReport(
            mode=mode,
            status=(
                ExecutionStatus.DRY_RUN
                if mode == ExecutionMode.DRY_RUN
                else ExecutionStatus.SUCCESS
            ),
            runbook_ids=[runbook.runbook_id for runbook in runbooks],
            started_at=now,
            completed_at=now,
            duration_ms=10.0,
        )

        return ExecutorControlReport(
            execution_report=execution,
        )


@pytest.mark.asyncio
async def test_orchestrator_executes_agent_4_in_dry_run():
    detector = StaticAnomalyDetector(build_anomaly_report())
    executor_control = RecordingExecutorControlAgent()

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
        executor_control_agent=executor_control,
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.SUCCESS
    assert result.executor_control_report is not None

    assert len(executor_control.calls) == 1
    assert executor_control.calls[0]["mode"] == ExecutionMode.DRY_RUN
    assert executor_control.calls[0]["approvals"] is None

    assert set(result.executor_control_report.execution_report.runbook_ids) == {
        runbook.runbook_id for runbook in result.runbooks
    }


@pytest.mark.asyncio
async def test_orchestrator_skips_agent_4_when_no_runbooks():
    detector = StaticAnomalyDetector(build_anomaly_report(include_anomalies=False))
    executor_control = RecordingExecutorControlAgent()

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
        executor_control_agent=executor_control,
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.SUCCESS
    assert result.runbooks == []
    assert result.executor_control_report is None
    assert executor_control.calls == []


@pytest.mark.asyncio
async def test_orchestrator_preserves_results_on_agent_4_failure():
    anomaly_report = build_anomaly_report()
    detector = StaticAnomalyDetector(anomaly_report)

    executor_control = RecordingExecutorControlAgent(
        error=RuntimeError("Synthetic Agent 4 failure.")
    )

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
        executor_control_agent=executor_control,
    )

    result = await orchestrator.run()

    assert result.status == PipelineStatus.FAILED
    assert result.failed_stage == PipelineStage.EXECUTOR_CONTROL
    assert "Synthetic Agent 4 failure" in result.error

    assert result.anomaly_report is not None
    assert result.diagnostic_report is not None
    assert result.runbooks
    assert result.executor_control_report is None

    assert len(executor_control.calls) == 1


@pytest.mark.asyncio
async def test_orchestrator_two_phase_live_approval_and_verification():
    class RemediationCatalog:
        def __init__(self) -> None:
            self._inner = RunbookCatalog()

        def get_template(self, hypothesis_code: str):
            return self._inner.get_template(hypothesis_code)

        def build_steps(self, hypothesis_code: str) -> list[RunbookStep]:
            steps = self._inner.build_steps(hypothesis_code)
            if hypothesis_code == "MEMORY_PRESSURE":
                steps.append(
                    RunbookStep(
                        step_id="remediate_memory_001",
                        title="Restart checkout container",
                        step_type=RunbookStepType.REMEDIATION,
                        action_ref="restart_container",
                        description="Restart the overloaded container.",
                        instructions=["Restart container checkout."],
                        expected_results=["Container recovers."],
                        requires_human_approval=True,
                    )
                )
            return steps

    class AllowAllAuthorizer:
        def is_authorized(self, approver_id: str) -> bool:
            return approver_id == "operator@sentinelops"

    class FakeRestartExecutor:
        def __init__(self) -> None:
            self.calls = []

        async def execute(self, request):
            self.calls.append(request)
            return ExecutorOutcome(
                succeeded=True,
                output_summary="Restarted checkout.",
            )

    class HealthyAfterRestartProvider:
        async def collect(self) -> HealthSnapshot:
            return HealthSnapshot(
                overall_status=HealthStatus.HEALTHY,
                components={
                    "container:checkout": HealthCheck(
                        status=HealthStatus.HEALTHY,
                        message="Container healthy after restart.",
                    )
                },
            )

    action_registry = ActionRegistry(
        [
            ActionDefinition(
                action_ref="restart_container",
                description="Restart an unhealthy container.",
            )
        ]
    )
    executor_registry = ExecutorRegistry(action_registry)
    executor = FakeRestartExecutor()
    executor_registry.register("restart_container", executor)

    execution_engine = ExecutionEngine(
        action_registry=action_registry,
        executor_registry=executor_registry,
        approval_gate=ApprovalGate(AllowAllAuthorizer()),
    )
    executor_control = ExecutorControlAgent(
        execution_engine=execution_engine,
        verifier=PostExecutionVerifier(HealthyAfterRestartProvider()),
    )

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=StaticAnomalyDetector(build_anomaly_report()),
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(
            catalog=RemediationCatalog(),
            action_registry=action_registry,
        ),
        executor_control_agent=executor_control,
    )

    # Phase 1: run pipeline in LIVE without approvals -> stops at AWAITING_APPROVAL.
    pending_pipeline = await orchestrator.run(
        execution_mode=ExecutionMode.LIVE,
    )

    assert pending_pipeline.status == PipelineStatus.DEGRADED
    assert pending_pipeline.executor_control_report is not None
    pending_exec = pending_pipeline.executor_control_report.execution_report
    assert pending_exec.status == ExecutionStatus.AWAITING_APPROVAL
    assert executor.calls == []

    awaiting = [
        step
        for step in pending_exec.step_results
        if step.status == StepExecutionStatus.AWAITING_APPROVAL
    ]
    assert len(awaiting) == 1
    target_step = awaiting[0]

    approvals = {
        (target_step.runbook_id, target_step.step_id): ApprovalDecision(
            execution_id=pending_exec.execution_id,
            runbook_id=target_step.runbook_id,
            step_id=target_step.step_id,
            action_ref=target_step.action_ref,
            intent_fingerprint=target_step.intent_fingerprint,
            outcome=ApprovalOutcome.APPROVED,
            decided_by="operator@sentinelops",
            decided_at=datetime.now(UTC),
            reason="Approved in integration test.",
        )
    }

    # Phase 2: resume execution with matching execution_id and approval.
    completed_pipeline = await orchestrator.resume_execution(
        pending_pipeline,
        execution_mode=ExecutionMode.LIVE,
        approvals=approvals,
    )

    assert completed_pipeline.status == PipelineStatus.SUCCESS
    assert completed_pipeline.executor_control_report is not None
    exec_report = completed_pipeline.executor_control_report.execution_report
    assert exec_report.execution_id == pending_exec.execution_id
    assert exec_report.status == ExecutionStatus.SUCCESS
    assert len(executor.calls) == 1
    assert executor.calls[0].execution_id == pending_exec.execution_id
    assert (
        completed_pipeline.executor_control_report.verification_report.overall_status
        == VerificationReportStatus.VERIFIED
    )


@pytest.mark.asyncio
async def test_orchestrator_resume_execution_requires_executor_control():
    pipeline = await build_pipeline_with_runbooks()

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=StaticAnomalyDetector(build_anomaly_report()),
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
    )

    with pytest.raises(ValueError, match="not configured"):
        await orchestrator.resume_execution(pipeline)


@pytest.mark.asyncio
async def test_orchestrator_resume_execution_requires_runbooks():
    detector = StaticAnomalyDetector(build_anomaly_report(include_anomalies=False))
    executor_control = RecordingExecutorControlAgent()

    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=detector,
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
        executor_control_agent=executor_control,
    )

    empty_pipeline = await orchestrator.run()

    with pytest.raises(ValueError, match="runbook outputs"):
        await orchestrator.resume_execution(empty_pipeline)


@pytest.mark.asyncio
async def test_docker_remediation_orchestrator_end_to_end():
    class FakePrometheusRuntime:
        def __init__(self, *, degraded: bool = True) -> None:
            self.degraded = degraded

        async def query(self, expression: str) -> dict[str, object]:
            if expression == "up":
                return {
                    "result": [
                        {
                            "metric": {"job": "otel-demo"},
                            "value": [1700000000, "1"],
                        }
                    ]
                }

            if not self.degraded:
                return {"result": []}

            if "container_memory_usage_total_bytes" in expression:
                return {
                    "result": [
                        {
                            "metric": {"container_name": "checkout"},
                            "value": [1700000000, "970000000"],
                        }
                    ]
                }
            if "container_memory_usage_limit_bytes" in expression:
                return {
                    "result": [
                        {
                            "metric": {"container_name": "checkout"},
                            "value": [1700000000, "1000000000"],
                        }
                    ]
                }
            return {"result": []}

    class FakeDockerContainer:
        def __init__(self, name: str) -> None:
            self.name = name
            self.health = "unhealthy"
            self.restart_calls: list[int] = []
            self.start_calls = 0
            self.stop_calls = 0
            self.pause_calls = 0
            self.unpause_calls = 0
            self.update_calls: list[dict[str, object]] = []

        @property
        def attrs(self) -> dict[str, object]:
            return {
                "State": {
                    "Status": "running",
                    "Running": True,
                    "Restarting": False,
                    "OOMKilled": False,
                    "ExitCode": 0,
                    "Health": {"Status": self.health},
                },
                "Config": {"Healthcheck": {"Test": ["CMD", "true"]}},
                "HostConfig": {"Memory": 500_000_000, "CpuQuota": 50_000},
                "RestartCount": len(self.restart_calls),
            }

        def restart(self, timeout: int = 10) -> None:
            self.restart_calls.append(timeout)
            self.health = "healthy"

        def start(self) -> None:
            self.start_calls += 1

        def stop(self, timeout: int = 10) -> None:
            self.stop_calls += 1

        def pause(self) -> None:
            self.pause_calls += 1

        def unpause(self) -> None:
            self.unpause_calls += 1

        def update(self, **kwargs) -> dict[str, object]:
            self.update_calls.append(kwargs)
            return {}

    class FakeDockerContainers:
        def __init__(self, container: FakeDockerContainer) -> None:
            self._container = container

        def list(self, all: bool = False, sparse: bool = True):
            return [self._container]

        def get(self, container_id: str) -> FakeDockerContainer:
            if container_id != self._container.name:
                raise LookupError(container_id)
            return self._container

    class FakeDockerRuntime:
        def __init__(self, container: FakeDockerContainer) -> None:
            self.containers = FakeDockerContainers(container)

    class OperatorAuthorizer:
        def is_authorized(self, approver_id: str) -> bool:
            return approver_id == "oncall@sentinelops"

    container = FakeDockerContainer("checkout")
    prometheus = FakePrometheusRuntime()
    docker_client = FakeDockerRuntime(container)
    history = {
        (ResourceType.CONTAINER, "checkout", "memory_utilization_ratio"): [
            0.39,
            0.40,
            0.41,
            0.39,
            0.40,
            0.41,
            0.39,
            0.40,
            0.41,
            0.40,
        ],
    }

    orchestrator = create_docker_remediation_orchestrator(
        prometheus_client=prometheus,
        docker_client=docker_client,
        allowed_containers=["checkout"],
        approval_gate=ApprovalGate(OperatorAuthorizer()),
        history=history,
    )

    pending = await orchestrator.run(execution_mode=ExecutionMode.LIVE)

    assert pending.status == PipelineStatus.DEGRADED
    assert pending.executor_control_report is not None
    pending_exec = pending.executor_control_report.execution_report
    assert pending_exec.status == ExecutionStatus.AWAITING_APPROVAL
    assert container.restart_calls == []

    awaiting_steps = [
        step
        for step in pending_exec.step_results
        if step.status == StepExecutionStatus.AWAITING_APPROVAL
    ]
    assert len(awaiting_steps) == 4

    # Approve restart + scale_resources on MEMORY_PRESSURE; reject the rest.
    approved_step_ids = {"memory_004", "memory_005"}
    approvals = {
        (step.runbook_id, step.step_id): ApprovalDecision(
            execution_id=pending_exec.execution_id,
            runbook_id=step.runbook_id,
            step_id=step.step_id,
            action_ref=step.action_ref,
            intent_fingerprint=step.intent_fingerprint,
            outcome=(
                ApprovalOutcome.APPROVED
                if step.step_id in approved_step_ids
                else ApprovalOutcome.REJECTED
            ),
            decided_by="oncall@sentinelops",
            decided_at=datetime.now(UTC),
            reason="Selective human approval in end-to-end test.",
        )
        for step in awaiting_steps
    }

    completed = await orchestrator.resume_execution(
        pending,
        execution_mode=ExecutionMode.LIVE,
        approvals=approvals,
    )

    assert completed.status == PipelineStatus.DEGRADED
    assert container.restart_calls == [10]
    assert container.update_calls == [{"mem_limit": 750_000_000, "cpu_quota": 75_000}]
    assert container.start_calls == 0
    assert container.stop_calls == 0
    assert container.pause_calls == 0
    assert container.unpause_calls == 0
    assert completed.executor_control_report is not None
    assert completed.executor_control_report.execution_report.status == ExecutionStatus.PARTIAL
    assert (
        completed.executor_control_report.verification_report.overall_status
        == VerificationReportStatus.VERIFIED
    )
