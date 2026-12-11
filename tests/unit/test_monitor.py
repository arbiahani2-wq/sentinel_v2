import asyncio
from datetime import UTC, datetime

import pytest

from sentinelops.core.monitor import MonitoringRunner
from sentinelops.core.storage import SQLiteStore
from sentinelops.models.agent import AnomalyDetectionReport
from sentinelops.models.metrics import MetricsSnapshot
from sentinelops.models.pipeline import PipelineReport, PipelineStatus


class FakeOrchestrator:
    def __init__(self, *, fail_first: bool = False) -> None:
        self.calls = 0
        self.active = 0
        self.max_concurrent = 0
        self._fail_first = fail_first

    async def run(self, *, execution_mode=None) -> PipelineReport:
        self.calls += 1
        self.active += 1
        self.max_concurrent = max(self.max_concurrent, self.active)
        try:
            await asyncio.sleep(0.01)
            if self._fail_first and self.calls == 1:
                raise RuntimeError("Transient scrape error.")
            now = datetime.now(UTC)
            anomaly = AnomalyDetectionReport(
                execution_status="success",
                started_at=now,
                completed_at=now,
                duration_ms=1.0,
                metrics_snapshot=MetricsSnapshot(),
                anomalies=[],
            )
            return PipelineReport(
                started_at=now,
                completed_at=now,
                duration_ms=1.0,
                status=PipelineStatus.SUCCESS,
                anomaly_report=anomaly,
            )
        finally:
            self.active -= 1


def test_monitoring_runner_validates_interval():
    orchestrator = FakeOrchestrator()

    for bad in (0, -5, True, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="interval_seconds"):
            MonitoringRunner(orchestrator, interval_seconds=bad)


@pytest.mark.asyncio
async def test_monitoring_runner_run_once_persists_report(tmp_path):
    db_path = tmp_path / "monitor.db"
    orchestrator = FakeOrchestrator()

    with SQLiteStore(db_path) as store:
        runner = MonitoringRunner(
            orchestrator,
            store=store,
            interval_seconds=60.0,
        )

        report = await runner.run_once()

        assert runner.run_count == 1
        assert runner.last_report == report
        assert runner.last_error is None
        assert store.get_pipeline_run(report.run_id) is not None


@pytest.mark.asyncio
async def test_monitoring_runner_prevents_overlapping_runs():
    orchestrator = FakeOrchestrator()
    runner = MonitoringRunner(orchestrator, interval_seconds=60.0)

    await asyncio.gather(runner.run_once(), runner.run_once())

    assert orchestrator.calls == 2
    assert orchestrator.max_concurrent == 1


@pytest.mark.asyncio
async def test_monitoring_runner_background_loop_recovers_and_stops(tmp_path):
    db_path = tmp_path / "loop.db"
    orchestrator = FakeOrchestrator(fail_first=True)

    with SQLiteStore(db_path) as store:
        runner = MonitoringRunner(
            orchestrator,
            store=store,
            interval_seconds=0.02,
        )

        async with runner:
            assert runner.is_running is True
            deadline = asyncio.get_running_loop().time() + 1.0
            while runner.run_count < 2:
                if asyncio.get_running_loop().time() > deadline:
                    raise AssertionError("Runner did not recover and complete two runs.")
                await asyncio.sleep(0.01)

        assert runner.is_running is False
        assert len(store.list_pipeline_runs()) >= 2
