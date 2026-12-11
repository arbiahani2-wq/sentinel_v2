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
from sentinelops.collectors.prometheus import PrometheusClient
from sentinelops.core.config import Settings, get_settings
from sentinelops.core.monitor import MonitoringRunner
from sentinelops.core.orchestrator import SentinelOpsOrchestrator
from sentinelops.core.storage import SQLiteStore
from sentinelops.health.docker import DockerHealthCollector
from sentinelops.health.engine import HealthEngine
from sentinelops.models.execution import (
    ApprovalDecision,
    ExecutionMode,
    StepExecutionStatus,
)
from sentinelops.models.pipeline import PipelineReport, PipelineStatus
from sentinelops.models.runbook import RunbookReport, RunbookStatus, RunbookStepType
from sentinelops.remediation.approval_gate import ApprovalGate
from sentinelops.remediation.runbook_catalog import RunbookCatalog

from .schemas import (
    ApiHealthResponse,
    ApprovalDecisionRequest,
    MonitorStatusResponse,
    PipelineRunRequest,
)
from .ui import DASHBOARD_HTML

_EXECUTABLE_STEP_TYPES = {
    RunbookStepType.REMEDIATION,
    RunbookStepType.ROLLBACK,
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
        return HTMLResponse(content=DASHBOARD_HTML)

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

    @app.post(
        "/api/v1/runbooks/{runbook_id}/decision",
        response_model=PipelineReport,
    )
    async def submit_decision(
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
        health_provider: HealthProvider = HealthEngine(
            prometheus_client,
            docker_collector=DockerHealthCollector(docker_client),
        )
        orchestrator = create_docker_remediation_orchestrator(
            prometheus_client=prometheus_client,
            docker_client=docker_client,
            allowed_containers=active_settings.allowed_remediation_containers,
            approval_gate=approval_gate,
            use_prometheus_history=True,
            restart_timeout_seconds=active_settings.docker_restart_timeout_seconds,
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
        start_monitor=active_settings.monitor_enabled,
        owns_store=True,
        on_close=shutdown_resources,
    )
