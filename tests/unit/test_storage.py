from datetime import UTC, datetime
from uuid import uuid4

import pytest

from sentinelops.agents.diagnostician import DiagnosticianAgent
from sentinelops.agents.runbook_generator import RunbookGeneratorAgent
from sentinelops.core.orchestrator import SentinelOpsOrchestrator
from sentinelops.core.storage import SQLiteStore
from sentinelops.models.agent import AnomalyDetectionReport
from sentinelops.models.anomaly import (
    Anomaly,
    AnomalySeverity,
    DetectionMethod,
    ResourceType,
)
from sentinelops.models.execution import ApprovalDecision, ApprovalOutcome
from sentinelops.models.metrics import ContainerMetrics, MetricsSnapshot
from sentinelops.models.pipeline import PipelineStatus
from sentinelops.models.runbook import RunbookStatus
from sentinelops.remediation.approval_gate import (
    ApprovalGate,
    ApprovalReplayError,
)
from sentinelops.remediation.executor_registry import ExecutionRequest


class StaticDetector:
    def __init__(self, *, degraded: bool = False) -> None:
        self._degraded = degraded

    async def run(self) -> AnomalyDetectionReport:
        now = datetime.now(UTC)
        return AnomalyDetectionReport(
            execution_status="degraded" if self._degraded else "success",
            started_at=now,
            completed_at=now,
            duration_ms=5.0,
            metrics_snapshot=MetricsSnapshot(
                containers={
                    "checkout": ContainerMetrics(
                        cpu_utilization_percent=92.0,
                        memory_usage_bytes=950_000_000,
                        memory_limit_bytes=1_000_000_000,
                    )
                }
            ),
            anomalies=[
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
                )
            ],
        )


async def generate_pipeline_report(*, degraded: bool = False):
    orchestrator = SentinelOpsOrchestrator(
        anomaly_detector=StaticDetector(degraded=degraded),
        diagnostician=DiagnosticianAgent(),
        runbook_generator=RunbookGeneratorAgent(),
    )
    return await orchestrator.run()


@pytest.mark.asyncio
async def test_sqlite_store_persists_pipeline_runs_and_runbooks(tmp_path):
    db_path = tmp_path / "sentinelops.db"
    report_ok = await generate_pipeline_report(degraded=False)
    report_degraded = await generate_pipeline_report(degraded=True)

    with SQLiteStore(db_path) as store:
        store.save_pipeline_run(report_ok)
        store.save_pipeline_run(report_degraded)

    # Reopen from disk to prove durability across instances.
    with SQLiteStore(db_path) as reopened:
        loaded_ok = reopened.get_pipeline_run(report_ok.run_id)
        assert loaded_ok is not None
        assert loaded_ok.run_id == report_ok.run_id
        assert loaded_ok.status == PipelineStatus.SUCCESS

        all_runs = reopened.list_pipeline_runs()
        assert len(all_runs) == 2

        degraded_runs = reopened.list_pipeline_runs(status=PipelineStatus.DEGRADED)
        assert [run.run_id for run in degraded_runs] == [report_degraded.run_id]

        target_runbook = report_ok.runbooks[0]
        loaded_runbook = reopened.get_runbook(target_runbook.runbook_id)
        assert loaded_runbook is not None
        assert loaded_runbook.runbook_id == target_runbook.runbook_id

        parent_pipeline = reopened.get_pipeline_by_runbook(target_runbook.runbook_id)
        assert parent_pipeline is not None
        assert parent_pipeline.run_id == report_ok.run_id

        ready_runbooks = reopened.list_runbooks(status=RunbookStatus.READY_FOR_REVIEW)
        assert len(ready_runbooks) == len(report_ok.runbooks)

        blocked_runbooks = reopened.list_runbooks(status=RunbookStatus.BLOCKED)
        assert len(blocked_runbooks) == len(report_degraded.runbooks)


def test_sqlite_approval_store_prevents_replay_across_restarts(tmp_path):
    class AllowOperator:
        def is_authorized(self, approver_id: str) -> bool:
            return approver_id == "operator-1"

    db_path = tmp_path / "approvals.db"
    now = datetime.now(UTC)
    request = ExecutionRequest(
        execution_id=uuid4(),
        runbook_id=uuid4(),
        step_id="memory_004",
        action_ref="docker.container.restart",
        intent_fingerprint="b" * 64,
        affected_resources=("container:checkout",),
    )
    decision = ApprovalDecision(
        execution_id=request.execution_id,
        runbook_id=request.runbook_id,
        step_id=request.step_id,
        action_ref=request.action_ref,
        intent_fingerprint=request.intent_fingerprint,
        outcome=ApprovalOutcome.APPROVED,
        decided_by="operator-1",
        decided_at=now,
    )

    with SQLiteStore(db_path) as store1:
        gate1 = ApprovalGate(
            AllowOperator(),
            clock=lambda: now,
            consumed_store=store1,
        )
        authorized = gate1.authorize(
            request,
            decision,
            approval_required=True,
        )
        assert authorized == decision
        assert store1.has_consumed(decision.approval_id) is True

    # Simulate process restart with a brand new ApprovalGate & SQLiteStore.
    with SQLiteStore(db_path) as store2:
        gate2 = ApprovalGate(
            AllowOperator(),
            clock=lambda: now,
            consumed_store=store2,
        )
        with pytest.raises(ApprovalReplayError):
            gate2.authorize(
                request,
                decision,
                approval_required=True,
            )
