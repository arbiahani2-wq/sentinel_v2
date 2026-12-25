import asyncio
import sys
import time
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from sentinelops.agents.factory import create_docker_remediation_orchestrator
from sentinelops.api import SetApproverAuthorizer, create_app, create_default_app
from sentinelops.api.ui import render_page
from sentinelops.collectors.history import PrometheusHistoryCollector
from sentinelops.core.config import Settings
from sentinelops.core.monitor import MonitoringRunner
from sentinelops.core.storage import SQLiteStore
from sentinelops.health.docker import DockerHealthCollector
from sentinelops.health.engine import HealthEngine
from sentinelops.models.anomaly import ResourceType
from sentinelops.models.execution import (
    ExecutionStatus,
    StepExecutionStatus,
)
from sentinelops.models.pipeline import PipelineStatus
from sentinelops.models.verification import VerificationReportStatus
from sentinelops.remediation.approval_gate import ApprovalGate


class FakePrometheusRuntime:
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
            "RestartCount": len(self.restart_calls),
        }

    def restart(self, timeout: int = 10) -> None:
        self.restart_calls.append(timeout)
        self.health = "healthy"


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


def build_test_app(tmp_path, history_provider=None, engine="classic"):
    db_path = tmp_path / "api.db"
    store = SQLiteStore(db_path)
    container = FakeDockerContainer("checkout")
    docker_client = FakeDockerRuntime(container)
    prometheus = FakePrometheusRuntime()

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
        ]
    }

    gate = ApprovalGate(
        SetApproverAuthorizer(["oncall@sentinelops"]),
        consumed_store=store,
    )
    orchestrator = create_docker_remediation_orchestrator(
        prometheus_client=prometheus,
        docker_client=docker_client,
        allowed_containers=["checkout"],
        approval_gate=gate,
        history=history,
        engine=engine,
        reobserve_delay_seconds=0,
    )
    runner = MonitoringRunner(
        orchestrator,
        store=store,
        interval_seconds=60.0,
    )
    health_engine = HealthEngine(
        prometheus,
        docker_collector=DockerHealthCollector(docker_client),
    )

    app = create_app(
        orchestrator=orchestrator,
        store=store,
        runner=runner,
        health_provider=health_engine,
        history_provider=history_provider,
        owns_store=True,
    )
    return app, store, container


@pytest.mark.asyncio
async def test_api_dashboard_and_health_endpoints(tmp_path):
    app, store, _ = build_test_app(tmp_path)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            for path, marker in (
                ("/", 'ACTIVE_PAGE = "overview"'),
                ("/approvals", 'ACTIVE_PAGE = "approvals"'),
                ("/diagnostics", 'ACTIVE_PAGE = "diagnostics"'),
                ("/history", 'ACTIVE_PAGE = "history"'),
            ):
                ui_resp = await client.get(path)
                assert ui_resp.status_code == 200
                assert "SentinelIOps" in ui_resp.text
                assert marker in ui_resp.text

            health_resp = await client.get("/health")
            assert health_resp.status_code == 200
            payload = health_resp.json()
            assert payload["status"] == "ok"
            assert payload["monitor"]["configured"] is True
            assert (
                payload["infrastructure"]["components"]["container:checkout"]["status"]
                == "unhealthy"
            )
    finally:
        store.close()


@pytest.mark.asyncio
async def test_api_pipeline_run_and_approval_execution_flow(tmp_path):
    app, store, container = build_test_app(tmp_path)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            run_resp = await client.post(
                "/api/v1/pipeline/run",
                json={"mode": "live"},
            )
            assert run_resp.status_code == 200
            pipeline = run_resp.json()
            assert pipeline["status"] == PipelineStatus.DEGRADED.value
            assert container.restart_calls == []

            list_resp = await client.get("/api/v1/pipelines")
            assert list_resp.status_code == 200
            assert len(list_resp.json()) == 1

            get_resp = await client.get(f"/api/v1/pipelines/{pipeline['run_id']}")
            assert get_resp.status_code == 200

            runbooks_resp = await client.get("/api/v1/runbooks")
            assert runbooks_resp.status_code == 200
            runbooks = runbooks_resp.json()
            memory_rb = next(rb for rb in runbooks if rb["hypothesis"]["code"] == "MEMORY_PRESSURE")

            # Non-remediation step cannot be approved for execution.
            non_exec_resp = await client.post(
                f"/api/v1/runbooks/{memory_rb['runbook_id']}/decision",
                json={
                    "step_id": "memory_001",
                    "outcome": "approved",
                    "decided_by": "oncall@sentinelops",
                },
            )
            assert non_exec_resp.status_code == 409

            # Unauthorized operator is rejected with 403 without restarting.
            unauth_resp = await client.post(
                f"/api/v1/runbooks/{memory_rb['runbook_id']}/decision",
                json={
                    "step_id": "memory_004",
                    "outcome": "approved",
                    "decided_by": "intruder@sentinelops",
                },
            )
            assert unauth_resp.status_code == 403
            assert container.restart_calls == []

            # Authorized approval executes container restart and verifies health.
            approve_resp = await client.post(
                f"/api/v1/runbooks/{memory_rb['runbook_id']}/decision",
                json={
                    "step_id": "memory_004",
                    "outcome": "approved",
                    "decided_by": "oncall@sentinelops",
                    "reason": "Restart checkout after memory spike.",
                },
            )
            assert approve_resp.status_code == 200
            completed = approve_resp.json()
            assert container.restart_calls == [10]

            exec_report = completed["executor_control_report"]["execution_report"]
            assert exec_report["status"] in {
                ExecutionStatus.SUCCESS.value,
                ExecutionStatus.PARTIAL.value,
            }
            approved_step = next(
                s
                for s in exec_report["step_results"]
                if s["runbook_id"] == memory_rb["runbook_id"] and s["step_id"] == "memory_004"
            )
            assert approved_step["status"] == StepExecutionStatus.SUCCEEDED.value
            assert (
                completed["executor_control_report"]["verification_report"]["overall_status"]
                == VerificationReportStatus.VERIFIED.value
            )

            # Re-submitting a decision for an already executed step is rejected.
            replay_resp = await client.post(
                f"/api/v1/runbooks/{memory_rb['runbook_id']}/decision",
                json={
                    "step_id": "memory_004",
                    "outcome": "approved",
                    "decided_by": "oncall@sentinelops",
                },
            )
            assert replay_resp.status_code == 409

            # Rejecting a second step preserves memory_004 as SUCCEEDED.
            second_resp = await client.post(
                f"/api/v1/runbooks/{memory_rb['runbook_id']}/decision",
                json={
                    "step_id": "memory_005",
                    "outcome": "rejected",
                    "decided_by": "oncall@sentinelops",
                    "reason": "Keep current resource limits.",
                },
            )
            assert second_resp.status_code == 200
            assert container.restart_calls == [10]
            merged_steps = {
                (s["runbook_id"], s["step_id"]): s["status"]
                for s in second_resp.json()["executor_control_report"]["execution_report"][
                    "step_results"
                ]
            }
            assert (
                merged_steps[(memory_rb["runbook_id"], "memory_004")]
                == StepExecutionStatus.SUCCEEDED.value
            )
            assert (
                merged_steps[(memory_rb["runbook_id"], "memory_005")]
                == StepExecutionStatus.APPROVAL_REJECTED.value
            )
    finally:
        store.close()


@pytest.mark.asyncio
async def test_api_rejection_and_not_found_handling(tmp_path):
    app, store, container = build_test_app(tmp_path)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            missing_id = uuid4()
            assert (await client.get(f"/api/v1/pipelines/{missing_id}")).status_code == 404
            assert (await client.get(f"/api/v1/runbooks/{missing_id}")).status_code == 404

            # Trigger DRY_RUN first, then submit rejection -> prepares LIVE & records rejection.
            dry_resp = await client.post("/api/v1/pipeline/run")
            assert dry_resp.status_code == 200
            runbooks = dry_resp.json()["runbooks"]
            memory_rb = next(rb for rb in runbooks if rb["hypothesis"]["code"] == "MEMORY_PRESSURE")

            reject_resp = await client.post(
                f"/api/v1/runbooks/{memory_rb['runbook_id']}/decision",
                json={
                    "step_id": "memory_004",
                    "outcome": "rejected",
                    "decided_by": "oncall@sentinelops",
                    "reason": "Defer restart during peak traffic.",
                },
            )
            assert reject_resp.status_code == 200
            assert container.restart_calls == []
            step_results = reject_resp.json()["executor_control_report"]["execution_report"][
                "step_results"
            ]
            rejected_step = next(
                s
                for s in step_results
                if s["runbook_id"] == memory_rb["runbook_id"] and s["step_id"] == "memory_004"
            )
            assert rejected_step["status"] == StepExecutionStatus.APPROVAL_REJECTED.value
    finally:
        store.close()


@pytest.mark.asyncio
async def test_create_default_app_fail_closed_and_docker_enabled(
    tmp_path,
    monkeypatch,
):
    default_settings = Settings(
        _env_file=None,
        database_path=str(tmp_path / "default.db"),
    )
    app = create_default_app(default_settings)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            health_resp = await client.get("/health")
            assert health_resp.status_code == 200
            assert health_resp.json()["monitor"]["configured"] is True

    closed = False

    class FakeDocker(FakeDockerRuntime):
        def close(self) -> None:
            nonlocal closed
            closed = True

    fake_docker_client = FakeDocker(FakeDockerContainer("checkout"))
    monkeypatch.setitem(
        sys.modules,
        "docker",
        SimpleNamespace(from_env=lambda: fake_docker_client),
    )

    docker_settings = Settings(
        _env_file=None,
        database_path=str(tmp_path / "docker.db"),
        allowed_remediation_containers=["checkout"],
        authorized_approvers=["oncall@sentinelops"],
    )
    docker_app = create_default_app(docker_settings)

    async with docker_app.router.lifespan_context(docker_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=docker_app),
            base_url="http://test",
        ) as client:
            assert (await client.get("/health")).status_code == 200

    assert closed is True


@pytest.mark.asyncio
async def test_api_monitor_start_and_stop_controls(tmp_path):
    app, store, _ = build_test_app(tmp_path)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            start_resp = await client.post("/api/v1/monitor/start")
            assert start_resp.status_code == 200
            assert start_resp.json()["running"] is True

            stop_resp = await client.post("/api/v1/monitor/stop")
            assert stop_resp.status_code == 200
            assert stop_resp.json()["running"] is False
    finally:
        store.close()


@pytest.mark.asyncio
async def test_api_monitor_controls_return_409_when_unconfigured(tmp_path):
    store = SQLiteStore(tmp_path / "no_runner.db")
    container = FakeDockerContainer("checkout")
    prometheus = FakePrometheusRuntime()
    orchestrator = create_docker_remediation_orchestrator(
        prometheus_client=prometheus,
        docker_client=FakeDockerRuntime(container),
        allowed_containers=["checkout"],
        approval_gate=ApprovalGate(
            SetApproverAuthorizer(["oncall@sentinelops"]),
            consumed_store=store,
        ),
    )
    app = create_app(
        orchestrator=orchestrator,
        store=store,
        runner=None,
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            assert (await client.post("/api/v1/monitor/start")).status_code == 409
            assert (await client.post("/api/v1/monitor/stop")).status_code == 409
    finally:
        store.close()


@pytest.mark.asyncio
async def test_api_simultaneous_approvals_execute_the_action_once(tmp_path):
    app, store, container = build_test_app(tmp_path)
    restart = container.restart

    def slow_restart(timeout: int = 10) -> None:
        time.sleep(0.2)
        restart(timeout)

    container.restart = slow_restart
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            run_resp = await client.post("/api/v1/pipeline/run")
            memory_rb = next(
                rb
                for rb in run_resp.json()["runbooks"]
                if rb["hypothesis"]["code"] == "MEMORY_PRESSURE"
            )
            url = f"/api/v1/runbooks/{memory_rb['runbook_id']}/decision"
            body = {
                "step_id": "memory_004",
                "outcome": "approved",
                "decided_by": "oncall@sentinelops",
            }

            responses = await asyncio.gather(
                client.post(url, json=body),
                client.post(url, json=body),
            )

            assert sorted(r.status_code for r in responses) == [200, 409]
            assert container.restart_calls == [10]
    finally:
        store.close()


@pytest.mark.parametrize("page", ["overview", "approvals", "diagnostics", "history"])
def test_console_page_is_self_contained(page):
    html = render_page(page)

    for placeholder in ("__CSS__", "__JS__", "__NAV_LINKS__", "__ACTIVE_PAGE__"):
        assert placeholder not in html
    assert f'const ACTIVE_PAGE = "{page}";' in html
    assert 'aria-current="page"' in html
    assert "innerHTML" not in html


class FakeRangePrometheus:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def query_range(self, expression, start, end, step):
        if self.fail:
            raise ConnectionError("Prometheus unavailable")
        return {
            "result": [
                {
                    "metric": {"container_name": "checkout"},
                    "values": [[1700000000, "0.5"], [1700000060, "NaN"], [1700000120, "0.9"]],
                }
            ]
        }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider", "expected_status"),
    [
        (PrometheusHistoryCollector(FakeRangePrometheus()), 200),
        (PrometheusHistoryCollector(FakeRangePrometheus(fail=True)), 503),
        (None, 503),
    ],
)
async def test_api_metric_history(tmp_path, provider, expected_status):
    app, store, _ = build_test_app(tmp_path, history_provider=provider)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/metrics/history")

        assert response.status_code == expected_status
        if expected_status == 200:
            payload = response.json()
            points = payload["containers"]["checkout"]["memory_utilization_ratio"]
            assert points == [[1700000000, 0.5], [1700000120, 0.9]]
            assert payload["thresholds"]["memory_utilization_ratio"] == {
                "warning": 0.8,
                "critical": 0.95,
            }
    finally:
        store.close()


@pytest.mark.asyncio
async def test_api_approval_flow_with_langgraph_engine(tmp_path):
    pytest.importorskip("langgraph")
    app, store, container = build_test_app(tmp_path, engine="langgraph")
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            run = (await client.post("/api/v1/pipeline/run?mode=live")).json()
            assert run["failed_stage"] is None
            assert container.restart_calls == []  # nothing runs before approval

            memory = next(
                rb for rb in run["runbooks"] if rb["hypothesis"]["code"] == "MEMORY_PRESSURE"
            )
            decision = await client.post(
                f"/api/v1/runbooks/{memory['runbook_id']}/decision",
                json={
                    "step_id": "memory_004",
                    "outcome": "approved",
                    "decided_by": "oncall@sentinelops",
                },
            )

            assert decision.status_code == 200
            assert len(container.restart_calls) == 1
    finally:
        store.close()
