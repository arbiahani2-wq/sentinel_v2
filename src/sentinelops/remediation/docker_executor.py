"""Controlled Docker remediation executors constrained by explicit allowlists."""

import asyncio
import math
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Protocol

from sentinelops.remediation.action_registry import (
    ActionDefinition,
    ActionRegistry,
)
from sentinelops.remediation.executor_registry import (
    ActionExecutor,
    ExecutionRequest,
    ExecutorOutcome,
)

DOCKER_CONTAINER_RESTART_ACTION = ActionDefinition(
    action_ref="docker.container.restart",
    description="Restart an allowlisted Docker container after human approval.",
)
DOCKER_CONTAINER_START_ACTION = ActionDefinition(
    action_ref="docker.container.start",
    description="Start an allowlisted stopped Docker container after human approval.",
)
DOCKER_CONTAINER_STOP_ACTION = ActionDefinition(
    action_ref="docker.container.stop",
    description="Stop an allowlisted Docker container after human approval.",
)
DOCKER_CONTAINER_PAUSE_ACTION = ActionDefinition(
    action_ref="docker.container.pause",
    description="Pause an allowlisted Docker container after human approval.",
)
DOCKER_CONTAINER_UNPAUSE_ACTION = ActionDefinition(
    action_ref="docker.container.unpause",
    description="Unpause an allowlisted Docker container after human approval.",
)
DOCKER_CONTAINER_SCALE_ACTION = ActionDefinition(
    action_ref="docker.container.scale_resources",
    description=(
        "Increase memory/CPU limits on an allowlisted Docker container within "
        "configured caps after human approval."
    ),
)

DOCKER_ACTIONS: tuple[ActionDefinition, ...] = (
    DOCKER_CONTAINER_RESTART_ACTION,
    DOCKER_CONTAINER_START_ACTION,
    DOCKER_CONTAINER_STOP_ACTION,
    DOCKER_CONTAINER_PAUSE_ACTION,
    DOCKER_CONTAINER_UNPAUSE_ACTION,
    DOCKER_CONTAINER_SCALE_ACTION,
)

_CONTAINER_RESOURCE_PREFIX = "container:"
_DEFAULT_MAX_MEMORY_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB
_DEFAULT_MAX_CPU_QUOTA = 200_000  # 2 vCPUs with standard 100ms period


class DockerContainerProtocol(Protocol):
    """Minimal Docker container interface needed for controlled remediation."""

    name: str
    attrs: dict[str, Any]

    def restart(self, timeout: int = 10) -> None: ...

    def start(self) -> None: ...

    def stop(self, timeout: int = 10) -> None: ...

    def pause(self) -> None: ...

    def unpause(self) -> None: ...

    def update(self, **kwargs: Any) -> dict[str, Any] | None: ...


class DockerContainerManagerProtocol(Protocol):
    """Minimal Docker container manager interface."""

    def get(self, container_id: str) -> DockerContainerProtocol: ...


class DockerClientProtocol(Protocol):
    """Minimal Docker client interface compatible with docker.DockerClient."""

    containers: DockerContainerManagerProtocol


class _BaseDockerContainerExecutor:
    """Shared allowlist validation and thread offloading for Docker actions."""

    def __init__(
        self,
        client: DockerClientProtocol,
        *,
        action_ref: str,
        allowed_containers: Iterable[str],
    ) -> None:
        normalized_containers = {
            name.strip() for name in allowed_containers if isinstance(name, str) and name.strip()
        }
        if not normalized_containers:
            raise ValueError("allowed_containers must contain at least one container name.")

        self._client = client
        self._action_ref = action_ref
        self._allowed_containers = frozenset(normalized_containers)

    @property
    def allowed_containers(self) -> frozenset[str]:
        """Return the set of container names permitted for remediation."""

        return self._allowed_containers

    async def execute(
        self,
        request: ExecutionRequest,
    ) -> ExecutorOutcome:
        """Validate targets against the allowlist and execute per container."""

        if request.action_ref != self._action_ref:
            return ExecutorOutcome(
                succeeded=False,
                error=(f"Unsupported action '{request.action_ref}' for {type(self).__name__}."),
            )

        targets = self._extract_container_targets(request.affected_resources)
        if not targets:
            return ExecutorOutcome(
                succeeded=False,
                error=(
                    "No target container resources (container:<name>) were "
                    "provided in the execution request."
                ),
            )

        unauthorized = [name for name in targets if name not in self._allowed_containers]
        if unauthorized:
            return ExecutorOutcome(
                succeeded=False,
                error=(
                    f"Target container(s) not in remediation allowlist: {', '.join(unauthorized)}."
                ),
            )

        summaries: list[str] = []
        for container_name in targets:
            try:
                summary = await asyncio.to_thread(
                    self._apply_sync,
                    container_name,
                )
            except Exception as exc:
                return ExecutorOutcome(
                    succeeded=False,
                    output_summary=("; ".join(summaries) if summaries else None),
                    error=(
                        f"Failed to execute '{self._action_ref}' on container "
                        f"'{container_name}': {type(exc).__name__}: {exc}"
                    )[:2000],
                )
            summaries.append(summary)

        return ExecutorOutcome(
            succeeded=True,
            output_summary="; ".join(summaries),
        )

    def _apply_sync(self, container_name: str) -> str:
        raise NotImplementedError

    @staticmethod
    def _extract_container_targets(
        affected_resources: Iterable[str],
    ) -> list[str]:
        targets: list[str] = []
        seen: set[str] = set()

        for resource in affected_resources:
            if not resource.startswith(_CONTAINER_RESOURCE_PREFIX):
                continue
            name = resource[len(_CONTAINER_RESOURCE_PREFIX) :].strip()
            if name and name not in seen:
                seen.add(name)
                targets.append(name)

        return targets


def _validate_positive_int(value: int, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value


class DockerContainerLifecycleExecutor(_BaseDockerContainerExecutor):
    """Execute one allowlisted container lifecycle action."""

    def __init__(
        self,
        client: DockerClientProtocol,
        *,
        action_ref: str,
        allowed_containers: Iterable[str],
        timeout_seconds: int = 10,
    ) -> None:
        _validate_positive_int(timeout_seconds, "timeout_seconds")

        handlers: dict[str, tuple[str, Callable[[DockerContainerProtocol], None]]] = {
            DOCKER_CONTAINER_RESTART_ACTION.action_ref: (
                "Restarted",
                lambda c: c.restart(timeout=timeout_seconds),
            ),
            DOCKER_CONTAINER_START_ACTION.action_ref: (
                "Started",
                lambda c: c.start(),
            ),
            DOCKER_CONTAINER_STOP_ACTION.action_ref: (
                "Stopped",
                lambda c: c.stop(timeout=timeout_seconds),
            ),
            DOCKER_CONTAINER_PAUSE_ACTION.action_ref: (
                "Paused",
                lambda c: c.pause(),
            ),
            DOCKER_CONTAINER_UNPAUSE_ACTION.action_ref: (
                "Unpaused",
                lambda c: c.unpause(),
            ),
        }

        if action_ref not in handlers:
            raise ValueError(f"Unsupported lifecycle action '{action_ref}'.")

        super().__init__(
            client,
            action_ref=action_ref,
            allowed_containers=allowed_containers,
        )
        self._timeout_seconds = timeout_seconds
        self._verb, self._handler = handlers[action_ref]

    def _apply_sync(self, container_name: str) -> str:
        container = self._client.containers.get(container_name)
        self._handler(container)
        return f"{self._verb} allowlisted container '{container_name}'."


class DockerContainerRestartExecutor(DockerContainerLifecycleExecutor):
    """Restart allowlisted containers referenced in an approved execution request."""

    def __init__(
        self,
        client: DockerClientProtocol,
        *,
        allowed_containers: Iterable[str],
        timeout_seconds: int = 10,
    ) -> None:
        super().__init__(
            client,
            action_ref=DOCKER_CONTAINER_RESTART_ACTION.action_ref,
            allowed_containers=allowed_containers,
            timeout_seconds=timeout_seconds,
        )


class DockerContainerScaleResourcesExecutor(_BaseDockerContainerExecutor):
    """Increase container memory/CPU limits within explicit safety caps."""

    def __init__(
        self,
        client: DockerClientProtocol,
        *,
        allowed_containers: Iterable[str],
        scale_factor: float = 1.5,
        max_memory_bytes: int = _DEFAULT_MAX_MEMORY_BYTES,
        max_cpu_quota: int = _DEFAULT_MAX_CPU_QUOTA,
    ) -> None:
        if (
            not isinstance(scale_factor, int | float)
            or isinstance(scale_factor, bool)
            or not math.isfinite(scale_factor)
            or scale_factor <= 1.0
        ):
            raise ValueError("scale_factor must be a finite number > 1.0.")

        _validate_positive_int(max_memory_bytes, "max_memory_bytes")
        _validate_positive_int(max_cpu_quota, "max_cpu_quota")

        super().__init__(
            client,
            action_ref=DOCKER_CONTAINER_SCALE_ACTION.action_ref,
            allowed_containers=allowed_containers,
        )
        self._scale_factor = float(scale_factor)
        self._max_memory_bytes = max_memory_bytes
        self._max_cpu_quota = max_cpu_quota

    def _apply_sync(self, container_name: str) -> str:
        container = self._client.containers.get(container_name)
        host_config = (getattr(container, "attrs", {}) or {}).get(
            "HostConfig",
            {},
        )
        if not isinstance(host_config, dict):
            raise ValueError("Container HostConfig inspection data is invalid.")

        current_mem = int(host_config.get("Memory") or 0)
        current_cpu = int(host_config.get("CpuQuota") or 0)

        update_kwargs: dict[str, int] = {}
        changes: list[str] = []

        if current_mem > 0:
            new_mem = min(
                int(current_mem * self._scale_factor),
                self._max_memory_bytes,
            )
            if new_mem > current_mem:
                update_kwargs["mem_limit"] = new_mem
                changes.append(f"mem_limit {current_mem} -> {new_mem} bytes")

        if current_cpu > 0:
            new_cpu = min(
                int(current_cpu * self._scale_factor),
                self._max_cpu_quota,
            )
            if new_cpu > current_cpu:
                update_kwargs["cpu_quota"] = new_cpu
                changes.append(f"cpu_quota {current_cpu} -> {new_cpu}")

        if not update_kwargs:
            raise ValueError("No scalable memory or CPU limit below configured cap.")

        container.update(**update_kwargs)
        return f"Scaled container '{container_name}' ({', '.join(changes)})."


def create_docker_action_registry() -> ActionRegistry:
    """Build an ActionRegistry populated with all trusted Docker actions."""

    return ActionRegistry(DOCKER_ACTIONS)


def create_docker_executors(
    client: DockerClientProtocol,
    *,
    allowed_containers: Iterable[str],
    timeout_seconds: int = 10,
    scale_factor: float = 1.5,
    max_memory_bytes: int = _DEFAULT_MAX_MEMORY_BYTES,
    max_cpu_quota: int = _DEFAULT_MAX_CPU_QUOTA,
) -> Mapping[str, ActionExecutor]:
    """Create trusted Docker executor mappings keyed by action_ref."""

    container_list = tuple(allowed_containers)
    executors: dict[str, ActionExecutor] = {
        action.action_ref: DockerContainerLifecycleExecutor(
            client,
            action_ref=action.action_ref,
            allowed_containers=container_list,
            timeout_seconds=timeout_seconds,
        )
        for action in (
            DOCKER_CONTAINER_RESTART_ACTION,
            DOCKER_CONTAINER_START_ACTION,
            DOCKER_CONTAINER_STOP_ACTION,
            DOCKER_CONTAINER_PAUSE_ACTION,
            DOCKER_CONTAINER_UNPAUSE_ACTION,
        )
    }
    executors[DOCKER_CONTAINER_SCALE_ACTION.action_ref] = DockerContainerScaleResourcesExecutor(
        client,
        allowed_containers=container_list,
        scale_factor=scale_factor,
        max_memory_bytes=max_memory_bytes,
        max_cpu_quota=max_cpu_quota,
    )
    return executors
