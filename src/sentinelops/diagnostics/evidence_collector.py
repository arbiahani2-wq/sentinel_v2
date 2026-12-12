"""Collect bounded Docker state and log evidence for Agent 2 RCA."""

from typing import Any, Protocol

from sentinelops.models.diagnosis import DiagnosticReport


class _DockerContainer(Protocol):
    name: str
    attrs: dict[str, Any]

    def logs(self, *, tail: int = 25, timestamps: bool = True) -> bytes | str: ...


class _DockerContainerManager(Protocol):
    def get(self, name: str) -> _DockerContainer: ...


class DockerEvidenceClient(Protocol):
    containers: _DockerContainerManager


class DockerEvidenceCollector:
    """Gather read-only container state and log tails for affected resources."""

    def __init__(
        self,
        client: DockerEvidenceClient,
        *,
        log_tail_lines: int = 25,
        max_line_chars: int = 200,
    ) -> None:
        self._client = client
        self._log_tail_lines = log_tail_lines
        self._max_line_chars = max_line_chars

    def collect_for_report(self, report: DiagnosticReport) -> dict[str, Any]:
        """Collect bounded evidence for unique container resources in a report."""

        container_names: list[str] = []
        seen: set[str] = set()
        for hypothesis in report.hypotheses:
            for resource in hypothesis.affected_resources:
                if not resource.startswith("container:"):
                    continue
                name = resource.removeprefix("container:").strip()
                if name and name not in seen:
                    seen.add(name)
                    container_names.append(name)

        if not container_names:
            return {}

        evidence: dict[str, Any] = {}
        for name in container_names:
            evidence[name] = self._collect_container(name)
        return evidence

    def _collect_container(self, name: str) -> dict[str, Any]:
        try:
            container = self._client.containers.get(name)
        except Exception as exc:
            return {"error": f"{type(exc).__name__}: {exc}"[:300]}

        attrs = container.attrs if isinstance(getattr(container, "attrs", None), dict) else {}
        state = attrs.get("State", {})
        if not isinstance(state, dict):
            state = {}

        entry: dict[str, Any] = {
            "docker_status": state.get("Status", "unknown"),
            "exit_code": state.get("ExitCode"),
            "oom_killed": bool(state.get("OOMKilled", False)),
            "restart_count": attrs.get("RestartCount", 0),
        }
        error_msg = state.get("Error")
        if error_msg:
            entry["state_error"] = str(error_msg)[:300]
        finished_at = state.get("FinishedAt")
        if finished_at:
            entry["finished_at"] = str(finished_at)

        try:
            raw_logs = container.logs(tail=self._log_tail_lines, timestamps=True)
            text = (
                raw_logs.decode("utf-8", errors="replace")
                if isinstance(raw_logs, (bytes, bytearray))
                else str(raw_logs)
            )
            lines = [
                line.strip()[: self._max_line_chars] for line in text.splitlines() if line.strip()
            ]
            entry["log_tail"] = lines[-self._log_tail_lines :]
        except Exception as exc:
            entry["log_error"] = f"{type(exc).__name__}: {exc}"[:300]

        return entry
