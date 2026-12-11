"""Periodic background monitoring loop for SentinelOps."""

import asyncio
import contextlib
import logging
import math
from datetime import UTC, datetime
from typing import Protocol

from sentinelops.models.execution import ExecutionMode
from sentinelops.models.pipeline import PipelineReport

logger = logging.getLogger(__name__)


class PipelineOrchestratorProtocol(Protocol):
    """Interface expected from the SentinelOps orchestrator."""

    async def run(
        self,
        *,
        execution_mode: ExecutionMode = ExecutionMode.DRY_RUN,
    ) -> PipelineReport:
        """Run one full observability-to-remediation cycle."""


class PipelineStoreProtocol(Protocol):
    """Persistence interface for storing completed pipeline runs."""

    def save_pipeline_run(self, report: PipelineReport) -> None:
        """Persist a pipeline report."""


class MonitoringRunner:
    """Execute the SentinelOps pipeline periodically and persist outputs."""

    def __init__(
        self,
        orchestrator: PipelineOrchestratorProtocol,
        *,
        store: PipelineStoreProtocol | None = None,
        interval_seconds: float = 60.0,
        execution_mode: ExecutionMode = ExecutionMode.DRY_RUN,
    ) -> None:
        if (
            not isinstance(interval_seconds, int | float)
            or isinstance(interval_seconds, bool)
            or not math.isfinite(interval_seconds)
            or interval_seconds <= 0
        ):
            raise ValueError("interval_seconds must be a positive number.")

        self._orchestrator = orchestrator
        self._store = store
        self._interval_seconds = float(interval_seconds)
        self._execution_mode = execution_mode

        self._run_lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

        self._run_count = 0
        self._last_run_at: datetime | None = None
        self._last_report: PipelineReport | None = None
        self._last_error: str | None = None

    @property
    def is_running(self) -> bool:
        """Return whether the background loop task is currently active."""

        return self._task is not None and not self._task.done()

    @property
    def run_count(self) -> int:
        return self._run_count

    @property
    def last_run_at(self) -> datetime | None:
        return self._last_run_at

    @property
    def last_report(self) -> PipelineReport | None:
        return self._last_report

    @property
    def last_error(self) -> str | None:
        return self._last_error

    async def run_once(self) -> PipelineReport:
        """Run one non-overlapping pipeline cycle and persist the report."""

        async with self._run_lock:
            self._last_run_at = datetime.now(UTC)
            try:
                report = await self._orchestrator.run(
                    execution_mode=self._execution_mode,
                )
                if self._store is not None:
                    await asyncio.to_thread(
                        self._store.save_pipeline_run,
                        report,
                    )
            except Exception as exc:
                self._last_error = f"{type(exc).__name__}: {exc}"
                logger.exception("Monitoring cycle failed.")
                raise

            self._run_count += 1
            self._last_report = report
            self._last_error = None
            return report

    def start(self) -> asyncio.Task[None]:
        """Start the periodic monitoring background task (idempotent)."""

        if self.is_running:
            assert self._task is not None
            return self._task

        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop())
        return self._task

    async def stop(self) -> None:
        """Stop the periodic monitoring loop and wait for clean shutdown."""

        if self._task is None:
            return

        self._stop_event.set()
        task = self._task
        self._task = None

        try:
            await task
        except asyncio.CancelledError:
            pass

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            with contextlib.suppress(Exception):
                await self.run_once()

            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self._interval_seconds,
                )
            except TimeoutError:
                continue

    async def __aenter__(self) -> "MonitoringRunner":
        self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.stop()
