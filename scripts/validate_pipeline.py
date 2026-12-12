"""End-to-end validation script for SentinelOps Agents 1-4."""

import argparse
import asyncio
import sys
from datetime import UTC, datetime
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from sentinelops.agents.factory import (  # noqa: E402
    create_docker_remediation_orchestrator,
    create_sentinelops_orchestrator,
)
from sentinelops.api import SetApproverAuthorizer  # noqa: E402
from sentinelops.collectors.prometheus import PrometheusClient  # noqa: E402
from sentinelops.core.storage import SQLiteStore  # noqa: E402
from sentinelops.health.docker import DockerHealthCollector  # noqa: E402
from sentinelops.health.engine import HealthEngine  # noqa: E402
from sentinelops.models.execution import (  # noqa: E402
    ApprovalDecision,
    ApprovalOutcome,
    ExecutionMode,
    StepExecutionStatus,
)
from sentinelops.remediation.approval_gate import ApprovalGate  # noqa: E402
from sentinelops.remediation.runbook_catalog import RunbookCatalog  # noqa: E402


def print_pipeline_summary(report) -> None:
    print("\n========== PIPELINE SUMMARY ==========")
    print(f"Run ID          : {report.run_id}")
    print(f"Pipeline status : {report.status.value}")
    print(f"Duration        : {report.duration_ms:.2f} ms")

    if report.failed_stage is not None:
        print(f"Failed stage    : {report.failed_stage.value}")
        print(f"Error           : {report.error}")
        return

    if report.anomaly_report is not None:
        print(
            f"Anomalies       : {report.anomaly_report.anomaly_count} "
            f"(status={report.anomaly_report.execution_status})"
        )

    if report.diagnostic_report is not None:
        print(
            f"Hypotheses      : {len(report.diagnostic_report.hypotheses)} "
            f"(status={report.diagnostic_report.diagnostic_status})"
        )
        for hypothesis in report.diagnostic_report.hypotheses:
            print(f"  - [{hypothesis.confidence.value}] {hypothesis.code}: {hypothesis.title}")

    print(f"Runbooks        : {len(report.runbooks)}")
    for runbook in report.runbooks:
        print(
            f"  - {runbook.runbook_id} ({runbook.hypothesis.code}) "
            f"status={runbook.status.value} "
            f"enrichment={runbook.enrichment_status.value}"
        )

    if report.executor_control_report is not None:
        exec_report = report.executor_control_report.execution_report
        print(
            f"Execution       : {exec_report.execution_id} "
            f"mode={exec_report.mode.value} status={exec_report.status.value}"
        )
        for step in exec_report.step_results:
            detail = step.output_summary or step.error or ""
            print(
                f"  - {step.step_id} [{step.status.value}] "
                f"action={step.action_ref or '-'} {detail}".strip()
            )

        verif = report.executor_control_report.verification_report
        if verif is not None:
            print(f"Verification    : {verif.overall_status.value}")


async def main(args: argparse.Namespace) -> None:
    mode = ExecutionMode(args.mode)
    if mode == ExecutionMode.LIVE and not args.allow_container:
        raise ValueError("LIVE mode requires at least one --allow-container target.")

    docker_client = None
    store = SQLiteStore(args.db)

    try:
        import docker

        docker_client = docker.from_env()
        docker_client.ping()
        print("Docker connection: OK")

        approvers = [args.approver] if args.approver else []
        gate = ApprovalGate(
            SetApproverAuthorizer(approvers),
            consumed_store=store,
        )

        async with PrometheusClient(base_url=args.url) as prometheus:
            monitored = args.monitor_container or args.allow_container or None
            if args.allow_container:
                orchestrator = create_docker_remediation_orchestrator(
                    prometheus_client=prometheus,
                    docker_client=docker_client,
                    allowed_containers=args.allow_container,
                    monitored_containers=monitored,
                    approval_gate=gate,
                    use_prometheus_history=not args.no_history,
                    history_window_seconds=args.window,
                    history_step_seconds=args.step,
                )
            else:
                health_engine = HealthEngine(
                    client=prometheus,
                    docker_collector=DockerHealthCollector(
                        docker_client,
                        monitored_containers=monitored,
                    ),
                )
                orchestrator = create_sentinelops_orchestrator(
                    prometheus_client=prometheus,
                    use_prometheus_history=not args.no_history,
                    history_window_seconds=args.window,
                    history_step_seconds=args.step,
                    health_provider=health_engine,
                    catalog=RunbookCatalog(),
                    enable_executor_control=True,
                    approval_gate=gate,
                    verification_health_provider=health_engine,
                )

            report = await orchestrator.run(execution_mode=mode)
            store.save_pipeline_run(report)
            print_pipeline_summary(report)

            if (
                mode == ExecutionMode.LIVE
                and args.approve_awaiting
                and args.approver
                and report.executor_control_report is not None
            ):
                exec_report = report.executor_control_report.execution_report
                awaiting = [
                    step
                    for step in exec_report.step_results
                    if step.status == StepExecutionStatus.AWAITING_APPROVAL
                ]
                if awaiting:
                    approvals = {
                        (step.runbook_id, step.step_id): ApprovalDecision(
                            execution_id=exec_report.execution_id,
                            runbook_id=step.runbook_id,
                            step_id=step.step_id,
                            action_ref=step.action_ref,
                            intent_fingerprint=step.intent_fingerprint,
                            outcome=ApprovalOutcome.APPROVED,
                            decided_by=args.approver,
                            decided_at=datetime.now(UTC),
                            reason="Explicit CLI approval during validation.",
                        )
                        for step in awaiting
                    }
                    resumed = await orchestrator.resume_execution(
                        report,
                        execution_mode=ExecutionMode.LIVE,
                        execution_id=exec_report.execution_id,
                        approvals=approvals,
                    )
                    store.save_pipeline_run(resumed)
                    print("\n--- After Explicit LIVE Approval ---")
                    print_pipeline_summary(resumed)

    finally:
        store.close()
        if docker_client is not None:
            docker_client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Validate SentinelOps pipeline against Prometheus and Docker."
    )
    parser.add_argument(
        "--url",
        default="http://localhost:9090",
        help="Prometheus base URL.",
    )
    parser.add_argument(
        "--db",
        default="sentinelops.db",
        help="SQLite database path for run persistence.",
    )
    parser.add_argument(
        "--mode",
        choices=("dry_run", "live"),
        default="dry_run",
        help="Execution mode (defaults to dry_run).",
    )
    parser.add_argument(
        "--allow-container",
        action="append",
        default=[],
        help="Container name allowlisted for controlled restart (repeatable).",
    )
    parser.add_argument(
        "--monitor-container",
        action="append",
        default=[],
        help="Container name to include in Docker health monitoring (repeatable).",
    )
    parser.add_argument(
        "--approver",
        default=None,
        help="Authorized operator ID for LIVE execution approvals.",
    )
    parser.add_argument(
        "--approve-awaiting",
        action="store_true",
        help="Explicitly approve awaiting LIVE steps using --approver.",
    )
    parser.add_argument(
        "--window",
        type=int,
        default=3600,
        help="Agent 1 history window in seconds.",
    )
    parser.add_argument(
        "--step",
        type=int,
        default=60,
        help="Agent 1 history step in seconds.",
    )
    parser.add_argument(
        "--no-history",
        action="store_true",
        help="Disable Agent 1 historical metric collection.",
    )

    arguments = parser.parse_args()
    if arguments.window <= 0 or arguments.step <= 0:
        parser.error("--window and --step must be positive.")

    try:
        asyncio.run(main(arguments))
    except Exception as exc:
        print(
            f"\nVALIDATION FAILED: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        raise SystemExit(1) from exc
