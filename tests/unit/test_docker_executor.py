from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from sentinelops.agents.runbook_generator import RunbookGeneratorAgent
from sentinelops.models.diagnosis import (
    DiagnosticConfidence,
    DiagnosticEvidence,
    DiagnosticEvidenceSource,
    DiagnosticReport,
    IncidentHypothesis,
)
from sentinelops.models.runbook import RunbookStepType
from sentinelops.remediation.docker_executor import (
    DOCKER_ACTIONS,
    DOCKER_CONTAINER_PAUSE_ACTION,
    DOCKER_CONTAINER_RESTART_ACTION,
    DOCKER_CONTAINER_SCALE_ACTION,
    DOCKER_CONTAINER_START_ACTION,
    DOCKER_CONTAINER_STOP_ACTION,
    DOCKER_CONTAINER_UNPAUSE_ACTION,
    DockerContainerLifecycleExecutor,
    DockerContainerRestartExecutor,
    DockerContainerScaleResourcesExecutor,
    create_docker_action_registry,
    create_docker_executors,
)
from sentinelops.remediation.executor_registry import ExecutionRequest
from sentinelops.remediation.runbook_catalog import RunbookCatalog


class FakeDockerContainer:
    def __init__(
        self,
        name: str,
        *,
        error: Exception | None = None,
        memory_limit: int = 500_000_000,
        cpu_quota: int = 50_000,
    ) -> None:
        self.name = name
        self._error = error
        self.attrs: dict[str, Any] = {
            "HostConfig": {
                "Memory": memory_limit,
                "CpuQuota": cpu_quota,
            }
        }
        self.restart_timeouts: list[int] = []
        self.stop_timeouts: list[int] = []
        self.events: list[str] = []
        self.update_calls: list[dict[str, Any]] = []

    def _raise_if_error(self) -> None:
        if self._error is not None:
            raise self._error

    def restart(self, timeout: int = 10) -> None:
        self._raise_if_error()
        self.restart_timeouts.append(timeout)
        self.events.append("restart")

    def start(self) -> None:
        self._raise_if_error()
        self.events.append("start")

    def stop(self, timeout: int = 10) -> None:
        self._raise_if_error()
        self.stop_timeouts.append(timeout)
        self.events.append("stop")

    def pause(self) -> None:
        self._raise_if_error()
        self.events.append("pause")

    def unpause(self) -> None:
        self._raise_if_error()
        self.events.append("unpause")

    def update(self, **kwargs: Any) -> dict[str, Any]:
        self._raise_if_error()
        self.update_calls.append(kwargs)
        self.events.append("update")
        return {}


class FakeDockerContainers:
    def __init__(self, containers: dict[str, FakeDockerContainer]) -> None:
        self._containers = containers
        self.requested: list[str] = []

    def get(self, container_id: str) -> FakeDockerContainer:
        self.requested.append(container_id)
        if container_id not in self._containers:
            raise LookupError(f"Container '{container_id}' not found.")
        return self._containers[container_id]


class FakeDockerClient:
    def __init__(self, containers: dict[str, FakeDockerContainer]) -> None:
        self.containers = FakeDockerContainers(containers)


def make_request(
    *,
    action_ref: str = DOCKER_CONTAINER_RESTART_ACTION.action_ref,
    affected_resources: tuple[str, ...] = ("container:checkout",),
) -> ExecutionRequest:
    return ExecutionRequest(
        execution_id=uuid4(),
        runbook_id=uuid4(),
        step_id="memory_004",
        action_ref=action_ref,
        intent_fingerprint="a" * 64,
        affected_resources=affected_resources,
    )


def test_executor_requires_non_empty_allowlist():
    client = FakeDockerClient({})

    with pytest.raises(ValueError, match="allowed_containers"):
        DockerContainerRestartExecutor(client, allowed_containers=[])

    with pytest.raises(ValueError, match="allowed_containers"):
        DockerContainerRestartExecutor(client, allowed_containers=["   "])


def test_executor_requires_positive_timeout_and_valid_lifecycle_action():
    client = FakeDockerClient({})

    with pytest.raises(ValueError, match="timeout_seconds"):
        DockerContainerRestartExecutor(
            client,
            allowed_containers=["checkout"],
            timeout_seconds=0,
        )

    with pytest.raises(ValueError, match="timeout_seconds"):
        DockerContainerRestartExecutor(
            client,
            allowed_containers=["checkout"],
            timeout_seconds=True,
        )

    with pytest.raises(ValueError, match="Unsupported lifecycle action"):
        DockerContainerLifecycleExecutor(
            client,
            action_ref="docker.container.destroy",
            allowed_containers=["checkout"],
        )


@pytest.mark.asyncio
async def test_restarts_allowlisted_container_and_deduplicates_targets():
    checkout = FakeDockerContainer("checkout")
    client = FakeDockerClient({"checkout": checkout})
    executor = DockerContainerRestartExecutor(
        client,
        allowed_containers=["checkout"],
        timeout_seconds=15,
    )

    outcome = await executor.execute(
        make_request(
            affected_resources=(
                "container:checkout",
                "service:checkout",
                "container:checkout",
            )
        )
    )

    assert outcome.succeeded is True
    assert outcome.error is None
    assert "checkout" in (outcome.output_summary or "")
    assert client.containers.requested == ["checkout"]
    assert checkout.restart_timeouts == [15]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("action", "expected_event"),
    [
        (DOCKER_CONTAINER_RESTART_ACTION, "restart"),
        (DOCKER_CONTAINER_START_ACTION, "start"),
        (DOCKER_CONTAINER_STOP_ACTION, "stop"),
        (DOCKER_CONTAINER_PAUSE_ACTION, "pause"),
        (DOCKER_CONTAINER_UNPAUSE_ACTION, "unpause"),
    ],
)
async def test_all_lifecycle_executors_run_on_allowlisted_container(
    action,
    expected_event: str,
):
    checkout = FakeDockerContainer("checkout")
    client = FakeDockerClient({"checkout": checkout})
    executors = create_docker_executors(
        client,
        allowed_containers=["checkout"],
        timeout_seconds=12,
    )

    outcome = await executors[action.action_ref].execute(make_request(action_ref=action.action_ref))

    assert outcome.succeeded is True
    assert checkout.events == [expected_event]
    if expected_event == "stop":
        assert checkout.stop_timeouts == [12]


@pytest.mark.asyncio
async def test_scale_resources_increases_limits_within_caps():
    checkout = FakeDockerContainer(
        "checkout",
        memory_limit=500_000_000,
        cpu_quota=80_000,
    )
    client = FakeDockerClient({"checkout": checkout})
    executor = DockerContainerScaleResourcesExecutor(
        client,
        allowed_containers=["checkout"],
        scale_factor=1.5,
        max_memory_bytes=700_000_000,
        max_cpu_quota=100_000,
    )

    outcome = await executor.execute(
        make_request(action_ref=DOCKER_CONTAINER_SCALE_ACTION.action_ref)
    )

    assert outcome.succeeded is True
    assert checkout.update_calls == [{"mem_limit": 700_000_000, "cpu_quota": 100_000}]
    assert "mem_limit 500000000 -> 700000000 bytes" in (outcome.output_summary or "")


@pytest.mark.asyncio
async def test_scale_resources_fails_when_unlimited_or_at_cap():
    unlimited = FakeDockerContainer(
        "checkout",
        memory_limit=0,
        cpu_quota=0,
    )
    client = FakeDockerClient({"checkout": unlimited})
    executor = DockerContainerScaleResourcesExecutor(
        client,
        allowed_containers=["checkout"],
    )

    outcome = await executor.execute(
        make_request(action_ref=DOCKER_CONTAINER_SCALE_ACTION.action_ref)
    )

    assert outcome.succeeded is False
    assert "No scalable memory or CPU limit" in (outcome.error or "")
    assert unlimited.update_calls == []


def test_scale_resources_validates_bounds():
    client = FakeDockerClient({})
    with pytest.raises(ValueError, match="scale_factor"):
        DockerContainerScaleResourcesExecutor(
            client,
            allowed_containers=["checkout"],
            scale_factor=1.0,
        )
    with pytest.raises(ValueError, match="max_memory_bytes"):
        DockerContainerScaleResourcesExecutor(
            client,
            allowed_containers=["checkout"],
            max_memory_bytes=0,
        )


@pytest.mark.asyncio
async def test_rejects_unallowlisted_container_without_touching_any():
    checkout = FakeDockerContainer("checkout")
    prometheus = FakeDockerContainer("prometheus")
    client = FakeDockerClient({"checkout": checkout, "prometheus": prometheus})
    executor = DockerContainerRestartExecutor(
        client,
        allowed_containers=["checkout"],
    )

    outcome = await executor.execute(
        make_request(affected_resources=("container:checkout", "container:prometheus"))
    )

    assert outcome.succeeded is False
    assert "not in remediation allowlist" in (outcome.error or "")
    assert "prometheus" in (outcome.error or "")
    assert client.containers.requested == []
    assert checkout.events == []
    assert prometheus.events == []


@pytest.mark.asyncio
async def test_rejects_missing_container_targets():
    client = FakeDockerClient({})
    executor = DockerContainerRestartExecutor(
        client,
        allowed_containers=["checkout"],
    )

    outcome = await executor.execute(make_request(affected_resources=("service:checkout",)))

    assert outcome.succeeded is False
    assert "No target container resources" in (outcome.error or "")


@pytest.mark.asyncio
async def test_rejects_unsupported_action_ref():
    client = FakeDockerClient({})
    executor = DockerContainerRestartExecutor(
        client,
        allowed_containers=["checkout"],
    )

    outcome = await executor.execute(make_request(action_ref="docker.container.stop"))

    assert outcome.succeeded is False
    assert "Unsupported action" in (outcome.error or "")


@pytest.mark.asyncio
async def test_returns_failed_outcome_when_docker_errors():
    checkout = FakeDockerContainer(
        "checkout",
        error=RuntimeError("Docker daemon unavailable"),
    )
    client = FakeDockerClient({"checkout": checkout})
    executor = DockerContainerRestartExecutor(
        client,
        allowed_containers=["checkout"],
    )

    outcome = await executor.execute(make_request())

    assert outcome.succeeded is False
    assert "Docker daemon unavailable" in (outcome.error or "")


def test_docker_registry_and_catalog_require_human_approval():
    registry = create_docker_action_registry()
    for action in DOCKER_ACTIONS:
        assert registry.is_registered(action.action_ref)

    client = FakeDockerClient({})
    executors = create_docker_executors(
        client,
        allowed_containers=["checkout"],
    )
    assert set(executors) == {action.action_ref for action in DOCKER_ACTIONS}

    default_catalog = RunbookCatalog()
    assert len(default_catalog.build_steps("MEMORY_PRESSURE")) == 3

    remediation_catalog = RunbookCatalog(include_remediation_steps=True)
    for code in (
        "MEMORY_PRESSURE",
        "CPU_PRESSURE",
        "CONTAINER_HEALTH_DEGRADATION",
    ):
        steps = remediation_catalog.build_steps(code)
        action_steps = [
            step
            for step in steps
            if step.step_type in {RunbookStepType.REMEDIATION, RunbookStepType.ROLLBACK}
        ]
        assert action_steps
        for step in action_steps:
            assert step.requires_human_approval is True
            assert registry.is_registered(step.action_ref)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("docker_status", "expected_actions"),
    [
        ("running", {"docker.container.restart", "docker.container.stop"}),
        ("exited", {"docker.container.start"}),
    ],
)
async def test_runbook_generator_filters_actions_by_docker_status(
    docker_status: str,
    expected_actions: set[str],
):
    now = datetime.now(UTC)
    registry = create_docker_action_registry()
    agent = RunbookGeneratorAgent(
        catalog=RunbookCatalog(include_remediation_steps=True),
        action_registry=registry,
    )
    diagnosis = DiagnosticReport(
        source_run_id=uuid4(),
        diagnostic_status="findings",
        health_status="available",
        started_at=now,
        completed_at=now,
        duration_ms=1.0,
        anomaly_count=0,
        hypotheses=[
            IncidentHypothesis(
                code="CONTAINER_HEALTH_DEGRADATION",
                title="Container health degradation",
                summary="Container is not healthy.",
                confidence=DiagnosticConfidence.MEDIUM,
                affected_resources=["container:checkout"],
                evidence=[
                    DiagnosticEvidence(
                        source=DiagnosticEvidenceSource.HEALTH,
                        description="Container health status observed.",
                        details={"docker_status": docker_status},
                    )
                ],
            )
        ],
    )

    runbooks = await agent.run(diagnosis)
    actions = {step.action_ref for step in runbooks[0].steps if step.action_ref is not None}
    assert actions == expected_actions
