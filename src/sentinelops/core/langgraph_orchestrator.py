"""LangGraph version of the SentinelOps workflow.

The four agents are the same as in the classic orchestrator. The graph adds one
loop: when the diagnosis is too weak, the system is observed again before any
runbook is written. Human approval is unchanged: the pipeline stops after
preparing actions, and a decision re-enters the graph at the execution node.
"""

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from time import perf_counter
from typing import Any, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from sentinelops.core.orchestrator import SentinelOpsOrchestrator
from sentinelops.models.agent import AnomalyDetectionReport
from sentinelops.models.diagnosis import DiagnosticReport
from sentinelops.models.execution import ApprovalDecision, ExecutionMode
from sentinelops.models.executor_control import ExecutorControlReport
from sentinelops.models.pipeline import PipelineReport, PipelineStage
from sentinelops.models.runbook import RunbookReport


class PipelineState(TypedDict, total=False):
    """Values passed between the nodes of one run."""

    started_at: datetime
    timer_start: float
    mode: ExecutionMode
    execution_id: UUID | None
    approvals: Mapping[tuple[UUID, str], ApprovalDecision] | None
    resume: bool
    observations: int
    latest_anomalies: AnomalyDetectionReport
    anomaly_report: AnomalyDetectionReport
    diagnostic_report: DiagnosticReport
    runbooks: list[RunbookReport]
    executor_control_report: ExecutorControlReport
    failure: PipelineReport


def is_weak_diagnosis(report: DiagnosticReport) -> bool:
    """Tell whether anomalies were seen but not convincingly explained."""

    if report.diagnostic_status == "inconclusive":
        return True
    return bool(report.hypotheses) and all(h.confidence == "low" for h in report.hypotheses)


class LangGraphOrchestrator(SentinelOpsOrchestrator):
    """Run the SentinelOps agents as a LangGraph state graph."""

    def __init__(
        self,
        *args: Any,
        max_observations: int = 2,
        reobserve_delay_seconds: float = 15.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        if max_observations < 1:
            raise ValueError("max_observations must be at least 1.")
        self._max_observations = max_observations
        self._reobserve_delay_seconds = reobserve_delay_seconds
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(PipelineState)
        builder.add_node("detect", self._detect)
        builder.add_node("diagnose", self._diagnose)
        builder.add_node("wait", self._wait)
        builder.add_node("plan", self._plan)
        builder.add_node("execute", self._execute)

        builder.add_conditional_edges(
            START, lambda s: "execute" if s.get("resume") else "detect", ["detect", "execute"]
        )
        builder.add_conditional_edges(
            "detect", lambda s: END if "failure" in s else "diagnose", ["diagnose", END]
        )
        builder.add_conditional_edges("diagnose", self._after_diagnosis, ["wait", "plan", END])
        builder.add_edge("wait", "detect")
        builder.add_conditional_edges("plan", self._after_plan, ["execute", END])
        builder.add_edge("execute", END)
        return builder.compile()

    # ---------- nodes ----------

    async def _detect(self, state: PipelineState) -> PipelineState:
        observations = state.get("observations", 0) + 1
        try:
            report = await self._anomaly_detector.run()
        except Exception as exc:
            if "diagnostic_report" in state:
                # A failed second look must not erase what was already found.
                return {"observations": self._max_observations, "latest_anomalies": None}
            return {"failure": self._fail(state, PipelineStage.ANOMALY_DETECTION, exc)}
        return {"observations": observations, "latest_anomalies": report}

    async def _diagnose(self, state: PipelineState) -> PipelineState:
        anomalies = state["latest_anomalies"]
        if anomalies is None:
            return {}
        try:
            diagnosis = await self._diagnostician.run(anomalies)
        except Exception as exc:
            if "diagnostic_report" in state:
                return {"observations": self._max_observations}
            return {
                "failure": self._fail(
                    state, PipelineStage.DIAGNOSIS, exc, anomaly_report=anomalies
                )
            }
        # A later observation replaces the first only when it explains more. A spike
        # that has disappeared in between stays visible to the operator.
        convincing = diagnosis.diagnostic_status == "findings" and not is_weak_diagnosis(diagnosis)
        if "diagnostic_report" in state and not convincing:
            return {}
        return {"anomaly_report": anomalies, "diagnostic_report": diagnosis}

    async def _wait(self, state: PipelineState) -> PipelineState:
        await asyncio.sleep(self._reobserve_delay_seconds)
        return {}

    async def _plan(self, state: PipelineState) -> PipelineState:
        try:
            runbooks = await self._runbook_generator.run(state["diagnostic_report"])
        except Exception as exc:
            return {
                "failure": self._fail(
                    state,
                    PipelineStage.RUNBOOK_GENERATION,
                    exc,
                    anomaly_report=state["anomaly_report"],
                    diagnostic_report=state["diagnostic_report"],
                )
            }
        return {"runbooks": runbooks}

    async def _execute(self, state: PipelineState) -> PipelineState:
        try:
            report = await self._run_executor_control(
                state["runbooks"],
                mode=state["mode"],
                execution_id=state.get("execution_id"),
                approvals=state.get("approvals"),
            )
        except Exception as exc:
            return {
                "failure": self._fail(
                    state,
                    PipelineStage.EXECUTOR_CONTROL,
                    exc,
                    anomaly_report=state["anomaly_report"],
                    diagnostic_report=state["diagnostic_report"],
                    runbooks=state["runbooks"],
                )
            }
        return {"executor_control_report": report}

    # ---------- routes ----------

    def _after_diagnosis(self, state: PipelineState) -> str:
        if "failure" in state:
            return END
        weak = is_weak_diagnosis(state["diagnostic_report"])
        if weak and state["observations"] < self._max_observations:
            return "wait"
        return "plan"

    def _after_plan(self, state: PipelineState) -> str:
        if "failure" in state or self._executor_control_agent is None or not state["runbooks"]:
            return END
        return "execute"

    # ---------- public interface, same as the classic orchestrator ----------

    async def run(
        self,
        *,
        execution_mode: ExecutionMode = ExecutionMode.DRY_RUN,
        execution_id: UUID | None = None,
        approvals: Mapping[tuple[UUID, str], ApprovalDecision] | None = None,
    ) -> PipelineReport:
        """Observe, diagnose, plan and prepare the actions."""

        return await self._invoke(
            {"mode": execution_mode, "execution_id": execution_id, "approvals": approvals}
        )

    async def resume_execution(
        self,
        pipeline_report: PipelineReport,
        *,
        execution_mode: ExecutionMode = ExecutionMode.LIVE,
        execution_id: UUID | None = None,
        approvals: Mapping[tuple[UUID, str], ApprovalDecision] | None = None,
    ) -> PipelineReport:
        """Apply a human decision to runbooks that were already generated."""

        if self._executor_control_agent is None:
            raise ValueError("Executor-Control agent is not configured.")

        if (
            pipeline_report.anomaly_report is None
            or pipeline_report.diagnostic_report is None
            or not pipeline_report.runbooks
        ):
            raise ValueError(
                "Pipeline report must contain anomaly, diagnostic, and runbook outputs."
            )

        if execution_id is None and pipeline_report.executor_control_report is not None:
            execution_id = pipeline_report.executor_control_report.execution_report.execution_id

        return await self._invoke(
            {
                "resume": True,
                "mode": execution_mode,
                "execution_id": execution_id,
                "approvals": approvals,
                "anomaly_report": pipeline_report.anomaly_report,
                "diagnostic_report": pipeline_report.diagnostic_report,
                "runbooks": pipeline_report.runbooks,
            }
        )

    async def _invoke(self, inputs: PipelineState) -> PipelineReport:
        inputs["started_at"] = datetime.now(UTC)
        inputs["timer_start"] = perf_counter()
        state = await self.graph.ainvoke(inputs)

        if "failure" in state:
            return state["failure"]

        executor_control_report = state.get("executor_control_report")
        status = self._resolve_pipeline_status(
            anomaly_report=state["anomaly_report"],
            diagnostic_report=state["diagnostic_report"],
            runbooks=state["runbooks"],
            executor_control_report=executor_control_report,
        )
        return self._build_report(
            status=status,
            started_at=state["started_at"],
            timer_start=state["timer_start"],
            anomaly_report=state["anomaly_report"],
            diagnostic_report=state["diagnostic_report"],
            runbooks=state["runbooks"],
            executor_control_report=executor_control_report,
        )

    def _fail(
        self, state: PipelineState, stage: PipelineStage, error: Exception, **outputs: Any
    ) -> PipelineReport:
        return self._build_failed_report(
            stage=stage,
            error=error,
            started_at=state["started_at"],
            timer_start=state["timer_start"],
            **outputs,
        )
