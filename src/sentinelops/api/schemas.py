"""Request and response schemas for the SentinelOps FastAPI backend."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from sentinelops.models.execution import ApprovalOutcome, ExecutionMode
from sentinelops.models.health import HealthSnapshot


class PipelineRunRequest(BaseModel):
    """Request payload to trigger a pipeline scan."""

    model_config = ConfigDict(extra="forbid")

    mode: ExecutionMode = ExecutionMode.DRY_RUN


class ApprovalDecisionRequest(BaseModel):
    """Human approval or rejection submitted via the API."""

    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(min_length=1, max_length=64)
    outcome: ApprovalOutcome
    decided_by: str = Field(min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=1000)


class MonitorStatusResponse(BaseModel):
    """Runtime status of the periodic monitoring runner."""

    configured: bool
    running: bool
    run_count: int
    last_run_at: datetime | None = None
    last_error: str | None = None


class MetricHistoryResponse(BaseModel):
    """Recent container samples as (unix time, value) pairs, with detection limits."""

    containers: dict[str, dict[str, list[tuple[float, float]]]]
    thresholds: dict[str, dict[str, float]]


class ApiHealthResponse(BaseModel):
    """Overall API and monitoring health response."""

    status: str
    monitor: MonitorStatusResponse
    infrastructure: HealthSnapshot | None = None
