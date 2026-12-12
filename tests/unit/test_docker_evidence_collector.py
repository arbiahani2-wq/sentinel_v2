from datetime import UTC, datetime
from uuid import uuid4

from sentinelops.diagnostics.evidence_collector import DockerEvidenceCollector
from sentinelops.models.diagnosis import (
    DiagnosticConfidence,
    DiagnosticEvidence,
    DiagnosticEvidenceSource,
    DiagnosticReport,
    IncidentHypothesis,
)


class FakeContainer:
    def __init__(self, name, attrs, logs=b""):
        self.name = name
        self.attrs = attrs
        self._logs = logs

    def logs(self, *, tail=25, timestamps=True):
        if isinstance(self._logs, Exception):
            raise self._logs
        return self._logs


class FakeContainerManager:
    def __init__(self, containers):
        self._containers = containers

    def get(self, name):
        if name not in self._containers:
            raise KeyError(f"missing {name}")
        return self._containers[name]


class FakeDockerClient:
    def __init__(self, containers):
        self.containers = FakeContainerManager(containers)


def make_report(resources):
    now = datetime.now(UTC)
    return DiagnosticReport(
        source_run_id=uuid4(),
        execution_status="success",
        diagnostic_status="findings",
        health_status="available",
        started_at=now,
        completed_at=now,
        duration_ms=2.0,
        anomaly_count=1,
        hypotheses=[
            IncidentHypothesis(
                code="MEMORY_PRESSURE",
                title="Memory pressure",
                summary="High memory usage.",
                confidence=DiagnosticConfidence.HIGH,
                affected_resources=resources,
                evidence=[
                    DiagnosticEvidence(
                        source=DiagnosticEvidenceSource.ANOMALY,
                        description="Memory exceeded threshold.",
                    )
                ],
            )
        ],
    )


def test_collects_state_and_truncated_log_tail():
    long_line = "x" * 260
    client = FakeDockerClient(
        {
            "checkout": FakeContainer(
                "checkout",
                {
                    "State": {
                        "Status": "running",
                        "ExitCode": 0,
                        "OOMKilled": False,
                        "Error": "",
                        "FinishedAt": "2026-12-12T10:00:00Z",
                    },
                    "RestartCount": 2,
                },
                logs=f"line1\nline2\n{long_line}\n".encode(),
            )
        }
    )
    collector = DockerEvidenceCollector(client, log_tail_lines=2, max_line_chars=200)
    result = collector.collect_for_report(make_report(["container:checkout", "host:node1"]))

    assert list(result.keys()) == ["checkout"]
    assert result["checkout"]["docker_status"] == "running"
    assert result["checkout"]["restart_count"] == 2
    assert len(result["checkout"]["log_tail"]) == 2
    assert len(result["checkout"]["log_tail"][1]) == 200


def test_handles_missing_container_and_log_failure():
    client = FakeDockerClient(
        {
            "frontend": FakeContainer(
                "frontend",
                {"State": {"Status": "exited", "ExitCode": 137, "OOMKilled": True}},
                logs=RuntimeError("logs unavailable"),
            )
        }
    )
    collector = DockerEvidenceCollector(client)
    result = collector.collect_for_report(make_report(["container:frontend", "container:ghost"]))

    assert result["frontend"]["oom_killed"] is True
    assert result["frontend"]["exit_code"] == 137
    assert "RuntimeError" in result["frontend"]["log_error"]
    assert "KeyError" in result["ghost"]["error"]
