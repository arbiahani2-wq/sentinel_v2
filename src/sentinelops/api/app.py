"""FastAPI backend exposing SentinelOps pipeline, runbooks, and approval controls."""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from sentinelops.agents.diagnostician import HealthProvider
from sentinelops.agents.factory import (
    create_docker_remediation_orchestrator,
    create_sentinelops_orchestrator,
)
from sentinelops.collectors.history import PrometheusHistoryCollector
from sentinelops.collectors.prometheus import PrometheusClient
from sentinelops.core.config import Settings, get_settings
from sentinelops.core.monitor import MonitoringRunner
from sentinelops.core.orchestrator import SentinelOpsOrchestrator
from sentinelops.core.rules_loader import DetectionRulesLoader
from sentinelops.core.storage import SQLiteStore
from sentinelops.health.docker import DockerHealthCollector
from sentinelops.health.engine import HealthEngine
from sentinelops.models.anomaly import ResourceType
from sentinelops.models.execution import (
    ApprovalDecision,
    ExecutionMode,
    ExecutionReport,
    ExecutionStatus,
    StepExecutionResult,
    StepExecutionStatus,
)
from sentinelops.models.executor_control import ExecutorControlReport
from sentinelops.models.pipeline import PipelineReport, PipelineStatus
from sentinelops.models.runbook import RunbookReport, RunbookStatus, RunbookStepType
from sentinelops.models.verification import VerificationReportStatus
from sentinelops.remediation.approval_gate import ApprovalGate
from sentinelops.remediation.runbook_catalog import RunbookCatalog

from .schemas import (
    ApiHealthResponse,
    ApprovalDecisionRequest,
    MetricHistoryResponse,
    MonitorStatusResponse,
    PipelineRunRequest,
)
from .ui import render_page

_EXECUTABLE_STEP_TYPES = {
    RunbookStepType.REMEDIATION,
    RunbookStepType.ROLLBACK,
}


def _container_thresholds() -> dict[str, dict[str, float]]:
    """Return the warning and critical limits the detector applies to containers."""

    return {
        rule.metric_name: {
            "warning": rule.warning_threshold,
            "critical": rule.critical_threshold,
        }
        for rule in DetectionRulesLoader().load().threshold_rules
        if rule.enabled and rule.resource_type == ResourceType.CONTAINER
    }


def _build_monitor_status(
    runner: MonitoringRunner | None,
) -> MonitorStatusResponse:
    return MonitorStatusResponse(
        configured=runner is not None,
        running=runner.is_running if runner is not None else False,
        run_count=runner.run_count if runner is not None else 0,
        last_run_at=runner.last_run_at if runner is not None else None,
        last_error=runner.last_error if runner is not None else None,
    )


class SetApproverAuthorizer:
    """Simple allowlist authorizer backed by configured operator IDs."""

    def __init__(self, authorized_ids: Iterable[str]) -> None:
        self._authorized_ids = frozenset(
            item.strip() for item in authorized_ids if isinstance(item, str) and item.strip()
        )

    def is_authorized(self, approver_id: str) -> bool:
        return approver_id.strip() in self._authorized_ids


def create_app(
    *,
    orchestrator: SentinelOpsOrchestrator,
    store: SQLiteStore,
    runner: MonitoringRunner | None = None,
    health_provider: HealthProvider | None = None,
    history_provider: PrometheusHistoryCollector | None = None,
    start_monitor: bool = False,
    owns_store: bool = False,
    on_close: Callable[[], Awaitable[Any] | Any] | None = None,
) -> FastAPI:
    """Create a FastAPI application wired with explicit SentinelOps dependencies."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_monitor and runner is not None:
            runner.start()
        try:
            yield
        finally:
            if runner is not None:
                await runner.stop()
            if on_close is not None:
                result = on_close()
                if asyncio.iscoroutine(result) or isinstance(result, Awaitable):
                    await result
            if owns_store:
                await asyncio.to_thread(store.close)

    app = FastAPI(
        title="SentinelIOps API",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def dashboard() -> HTMLResponse:
        return HTMLResponse(content=render_page("overview"))

    @app.get("/approvals", response_class=HTMLResponse, include_in_schema=False)
    async def approvals_page() -> HTMLResponse:
        return HTMLResponse(content=render_page("approvals"))

    @app.get("/diagnostics", response_class=HTMLResponse, include_in_schema=False)
    async def diagnostics_page() -> HTMLResponse:
        return HTMLResponse(content=render_page("diagnostics"))

    @app.get("/history", response_class=HTMLResponse, include_in_schema=False)
    async def history_page() -> HTMLResponse:
        return HTMLResponse(content=render_page("history"))

    @app.get("/health", response_model=ApiHealthResponse)
    async def health() -> ApiHealthResponse:
        infra_snapshot = None
        if health_provider is not None:
            try:
                infra_snapshot = await health_provider.collect()
            except Exception:
                infra_snapshot = None

        return ApiHealthResponse(
            status="ok",
            monitor=_build_monitor_status(runner),
            infrastructure=infra_snapshot,
        )

    @app.get("/api/v1/metrics/history", response_model=MetricHistoryResponse)
    async def metric_history() -> MetricHistoryResponse:
        if history_provider is None:
            raise HTTPException(status_code=503, detail="Metric history is not configured.")
        try:
            history = await history_provider.collect()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Metric history is unavailable.") from exc

        containers: dict[str, dict[str, list[tuple[float, float]]]] = {}
        for key, values in history.items():
            _, name, metric = key
            points = list(zip(history.timestamps.get(key, []), values, strict=False))
            containers.setdefault(name, {})[metric] = points

        return MetricHistoryResponse(containers=containers, thresholds=_container_thresholds())

    @app.post("/api/v1/monitor/start", response_model=MonitorStatusResponse)
    async def start_monitor_loop() -> MonitorStatusResponse:
        if runner is None:
            raise HTTPException(
                status_code=409,
                detail="MonitoringRunner is not configured.",
            )
        runner.start()
        return _build_monitor_status(runner)

    @app.post("/api/v1/monitor/stop", response_model=MonitorStatusResponse)
    async def stop_monitor_loop() -> MonitorStatusResponse:
        if runner is None:
            raise HTTPException(
                status_code=409,
                detail="MonitoringRunner is not configured.",
            )
        await runner.stop()
        return _build_monitor_status(runner)

    @app.post("/api/v1/pipeline/run", response_model=PipelineReport)
    async def trigger_pipeline(
        payload: PipelineRunRequest | None = None,
    ) -> PipelineReport:
        mode = payload.mode if payload is not None else ExecutionMode.DRY_RUN
        report = await orchestrator.run(execution_mode=mode)
        await asyncio.to_thread(store.save_pipeline_run, report)
        return report

    @app.get("/api/v1/pipelines", response_model=list[PipelineReport])
    async def list_pipelines(
        limit: int = Query(default=20, ge=1, le=200),
        status: PipelineStatus | None = None,
    ) -> list[PipelineReport]:
        return await asyncio.to_thread(
            store.list_pipeline_runs,
            limit=limit,
            status=status,
        )

    @app.get("/api/v1/pipelines/{run_id}", response_model=PipelineReport)
    async def get_pipeline(run_id: UUID) -> PipelineReport:
        report = await asyncio.to_thread(store.get_pipeline_run, run_id)
        if report is None:
            raise HTTPException(
                status_code=404,
                detail="Pipeline run not found.",
            )
        return report

    @app.get("/api/v1/runbooks", response_model=list[RunbookReport])
    async def list_runbooks(
        limit: int = Query(default=50, ge=1, le=200),
        status: RunbookStatus | None = None,
    ) -> list[RunbookReport]:
        return await asyncio.to_thread(
            store.list_runbooks,
            limit=limit,
            status=status,
        )

    @app.get("/api/v1/runbooks/{runbook_id}", response_model=RunbookReport)
    async def get_runbook(runbook_id: UUID) -> RunbookReport:
        runbook = await asyncio.to_thread(store.get_runbook, runbook_id)
        if runbook is None:
            raise HTTPException(status_code=404, detail="Runbook not found.")
        return runbook

    # Decisions read, execute and save the same stored pipeline, so they run one at a
    # time. This covers a single server process, not several uvicorn workers.
    decision_lock = asyncio.Lock()

    @app.post(
        "/api/v1/runbooks/{runbook_id}/decision",
        response_model=PipelineReport,
    )
    async def submit_decision(
        runbook_id: UUID,
        body: ApprovalDecisionRequest,
    ) -> PipelineReport:
        async with decision_lock:
            return await apply_decision(runbook_id, body)

    async def apply_decision(
        runbook_id: UUID,
        body: ApprovalDecisionRequest,
    ) -> PipelineReport:
        pipeline = await asyncio.to_thread(
            store.get_pipeline_by_runbook,
            runbook_id,
        )
        if pipeline is None:
            raise HTTPException(status_code=404, detail="Runbook not found.")

        target_runbook = next(
            (rb for rb in pipeline.runbooks if rb.runbook_id == runbook_id),
            None,
        )
        if target_runbook is None:
            raise HTTPException(status_code=404, detail="Runbook not found.")

        if target_runbook.status != RunbookStatus.READY_FOR_REVIEW or target_runbook.blockers:
            raise HTTPException(
                status_code=409,
                detail="Runbook is blocked and cannot be approved.",
            )

        target_step = next(
            (s for s in target_runbook.steps if s.step_id == body.step_id),
            None,
        )
        if target_step is None:
            raise HTTPException(status_code=404, detail="Runbook step not found.")

        if target_step.step_type not in _EXECUTABLE_STEP_TYPES or target_step.action_ref is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Only remediation or rollback steps with a trusted "
                    "action_ref can receive execution decisions."
                ),
            )

        try:
            prepared_pipeline = await _ensure_live_execution_context(
                orchestrator,
                pipeline,
                runbook_id,
                target_step.step_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        exec_report = prepared_pipeline.executor_control_report.execution_report
        existing_step = next(
            (
                item
                for item in exec_report.step_results
                if item.runbook_id == runbook_id and item.step_id == target_step.step_id
            ),
            None,
        )
        if existing_step is None or existing_step.intent_fingerprint is None:
            raise HTTPException(
                status_code=409,
                detail="Execution intent fingerprint is unavailable.",
            )

        if existing_step.status in {
            StepExecutionStatus.SUCCEEDED,
            StepExecutionStatus.APPROVAL_REJECTED,
        }:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Step '{target_step.step_id}' already has terminal "
                    f"status '{existing_step.status.value}'."
                ),
            )

        if existing_step.status == StepExecutionStatus.BLOCKED:
            raise HTTPException(
                status_code=409,
                detail=existing_step.error or "Execution step is blocked.",
            )

        decision = ApprovalDecision(
            execution_id=exec_report.execution_id,
            runbook_id=runbook_id,
            step_id=target_step.step_id,
            action_ref=target_step.action_ref,
            intent_fingerprint=existing_step.intent_fingerprint,
            outcome=body.outcome,
            decided_by=body.decided_by,
            decided_at=datetime.now(UTC),
            reason=body.reason,
        )

        updated_pipeline = await orchestrator.resume_execution(
            prepared_pipeline,
            execution_mode=ExecutionMode.LIVE,
            execution_id=exec_report.execution_id,
            approvals={(runbook_id, target_step.step_id): decision},
        )

        updated_exec = updated_pipeline.executor_control_report
        if updated_exec is not None:
            updated_step = next(
                (
                    item
                    for item in updated_exec.execution_report.step_results
                    if item.runbook_id == runbook_id and item.step_id == target_step.step_id
                ),
                None,
            )
            if updated_step is not None and updated_step.status == StepExecutionStatus.BLOCKED:
                error_text = updated_step.error or "Approval blocked."
                status_code = 403 if "not authorized" in error_text.lower() else 409
                raise HTTPException(status_code=status_code, detail=error_text)

            updated_pipeline = _merge_prior_terminal_steps(
                prepared_pipeline,
                updated_pipeline,
                target_key=(runbook_id, target_step.step_id),
            )

        await asyncio.to_thread(store.save_pipeline_run, updated_pipeline)
        return updated_pipeline

    return app


async def _ensure_live_execution_context(
    orchestrator: SentinelOpsOrchestrator,
    pipeline: PipelineReport,
    runbook_id: UUID,
    step_id: str,
) -> PipelineReport:
    """Prepare a LIVE ExecutionReport (with execution_id and fingerprint) if missing."""

    control = pipeline.executor_control_report
    if control is not None and control.execution_report.mode == ExecutionMode.LIVE:
        has_step = any(
            item.runbook_id == runbook_id and item.step_id == step_id
            for item in control.execution_report.step_results
        )
        if has_step:
            return pipeline

    return await orchestrator.resume_execution(
        pipeline,
        execution_mode=ExecutionMode.LIVE,
    )


def _derive_live_execution_status(results: list[StepExecutionResult]) -> ExecutionStatus:
    statuses = {result.status for result in results}
    has_success = StepExecutionStatus.SUCCEEDED in statuses
    has_failure = StepExecutionStatus.FAILED in statuses
    has_pending = StepExecutionStatus.AWAITING_APPROVAL in statuses
    has_rejection = StepExecutionStatus.APPROVAL_REJECTED in statuses
    has_blocked = StepExecutionStatus.BLOCKED in statuses

    if has_success and (has_failure or has_pending or has_rejection or has_blocked):
        return ExecutionStatus.PARTIAL
    if has_failure:
        return ExecutionStatus.FAILED
    if has_pending:
        return ExecutionStatus.AWAITING_APPROVAL
    if has_rejection or has_blocked:
        return ExecutionStatus.BLOCKED
    return ExecutionStatus.SUCCESS


def _merge_prior_terminal_steps(
    prior_pipeline: PipelineReport,
    updated_pipeline: PipelineReport,
    *,
    target_key: tuple[UUID, str],
) -> PipelineReport:
    """Preserve earlier SUCCEEDED or APPROVAL_REJECTED step decisions across sequential calls."""

    prior_ctrl = prior_pipeline.executor_control_report
    new_ctrl = updated_pipeline.executor_control_report
    if prior_ctrl is None or new_ctrl is None:
        return updated_pipeline

    terminal_statuses = {
        StepExecutionStatus.SUCCEEDED,
        StepExecutionStatus.APPROVAL_REJECTED,
    }
    prior_terminal = {
        (sr.runbook_id, sr.step_id): sr
        for sr in prior_ctrl.execution_report.step_results
        if sr.status in terminal_statuses and (sr.runbook_id, sr.step_id) != target_key
    }
    if not prior_terminal:
        return updated_pipeline

    new_exec = new_ctrl.execution_report
    merged_results = [
        prior_terminal.get((sr.runbook_id, sr.step_id), sr) for sr in new_exec.step_results
    ]
    merged_status = _derive_live_execution_status(merged_results)

    merged_exec = ExecutionReport(
        execution_id=new_exec.execution_id,
        mode=new_exec.mode,
        status=merged_status,
        runbook_ids=new_exec.runbook_ids,
        step_results=merged_results,
        started_at=new_exec.started_at,
        completed_at=new_exec.completed_at,
        duration_ms=new_exec.duration_ms,
        error=(
            "All attempted actions failed." if merged_status == ExecutionStatus.FAILED else None
        ),
    )
    merged_ctrl = ExecutorControlReport(
        execution_report=merged_exec,
        verification_report=new_ctrl.verification_report,
    )

    degraded = (
        (
            updated_pipeline.anomaly_report is not None
            and updated_pipeline.anomaly_report.execution_status == "degraded"
        )
        or (
            updated_pipeline.diagnostic_report is not None
            and (
                updated_pipeline.diagnostic_report.execution_status == "degraded"
                or updated_pipeline.diagnostic_report.diagnostic_status == "inconclusive"
            )
        )
        or any(rb.status == RunbookStatus.BLOCKED for rb in updated_pipeline.runbooks)
    )

    if merged_status not in {ExecutionStatus.DRY_RUN, ExecutionStatus.SUCCESS}:
        degraded = True
    if (
        new_ctrl.verification_report is not None
        and new_ctrl.verification_report.overall_status != VerificationReportStatus.VERIFIED
    ):
        degraded = True

    return PipelineReport(
        run_id=updated_pipeline.run_id,
        started_at=updated_pipeline.started_at,
        completed_at=updated_pipeline.completed_at,
        duration_ms=updated_pipeline.duration_ms,
        status=PipelineStatus.DEGRADED if degraded else PipelineStatus.SUCCESS,
        anomaly_report=updated_pipeline.anomaly_report,
        diagnostic_report=updated_pipeline.diagnostic_report,
        runbooks=updated_pipeline.runbooks,
        executor_control_report=merged_ctrl,
    )


def create_default_app(settings: Settings | None = None) -> FastAPI:
    """Build the default runtime FastAPI app from environment settings."""

    active_settings = settings or get_settings()
    store = SQLiteStore(active_settings.database_path)
    prometheus_client = PrometheusClient(
        base_url=active_settings.prometheus_url,
        timeout_seconds=active_settings.prometheus_timeout_seconds,
    )
    approval_gate = ApprovalGate(
        SetApproverAuthorizer(active_settings.authorized_approvers),
        consumed_store=store,
    )

    docker_client = None
    if active_settings.allowed_remediation_containers:
        import docker

        docker_client = docker.from_env()
        monitored = (
            active_settings.monitored_containers or active_settings.allowed_remediation_containers
        )
        health_provider: HealthProvider = HealthEngine(
            prometheus_client,
            docker_collector=DockerHealthCollector(
                docker_client,
                monitored_containers=monitored,
            ),
        )
        orchestrator = create_docker_remediation_orchestrator(
            prometheus_client=prometheus_client,
            docker_client=docker_client,
            allowed_containers=active_settings.allowed_remediation_containers,
            monitored_containers=monitored,
            approval_gate=approval_gate,
            use_prometheus_history=True,
            restart_timeout_seconds=active_settings.docker_restart_timeout_seconds,
            engine=active_settings.orchestrator_engine,
            reobserve_delay_seconds=active_settings.reobserve_delay_seconds,
        )
    else:
        health_provider = HealthEngine(prometheus_client)
        orchestrator = create_sentinelops_orchestrator(
            prometheus_client=prometheus_client,
            use_prometheus_history=True,
            health_provider=health_provider,
            catalog=RunbookCatalog(),
            enable_executor_control=True,
            approval_gate=approval_gate,
            verification_health_provider=health_provider,
            engine=active_settings.orchestrator_engine,
            reobserve_delay_seconds=active_settings.reobserve_delay_seconds,
        )

    runner = MonitoringRunner(
        orchestrator,
        store=store,
        interval_seconds=active_settings.monitor_interval_seconds,
    )

    async def shutdown_resources() -> None:
        await prometheus_client.close()
        if docker_client is not None:
            docker_client.close()

    return create_app(
        orchestrator=orchestrator,
        store=store,
        runner=runner,
        health_provider=health_provider,
        history_provider=PrometheusHistoryCollector(prometheus_client),
        start_monitor=active_settings.monitor_enabled,
        owns_store=True,
        on_close=shutdown_resources,
    )
