"""SQLite persistence for pipeline runs, runbooks, and consumed approvals."""

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sentinelops.models.execution import ApprovalDecision
from sentinelops.models.pipeline import PipelineReport, PipelineStatus
from sentinelops.models.runbook import RunbookReport, RunbookStatus


class SQLiteStore:
    """Thread-safe SQLite repository using the Python standard library."""

    def __init__(self, database_path: str | Path = "sentinelops.db") -> None:
        self._database_path = str(database_path)
        if self._database_path != ":memory:":
            Path(self._database_path).parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._conn = sqlite3.connect(
            self._database_path,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        with self._lock, self._conn:
            if self._database_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS pipeline_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    execution_id TEXT,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_pipeline_runs_started_at
                    ON pipeline_runs (started_at DESC);

                CREATE INDEX IF NOT EXISTS idx_pipeline_runs_status
                    ON pipeline_runs (status);

                CREATE TABLE IF NOT EXISTS runbooks (
                    runbook_id TEXT PRIMARY KEY,
                    pipeline_run_id TEXT NOT NULL,
                    hypothesis_code TEXT NOT NULL,
                    status TEXT NOT NULL,
                    human_approval_required INTEGER NOT NULL,
                    generated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    FOREIGN KEY (pipeline_run_id)
                        REFERENCES pipeline_runs (run_id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_runbooks_status
                    ON runbooks (status);

                CREATE INDEX IF NOT EXISTS idx_runbooks_pipeline_run_id
                    ON runbooks (pipeline_run_id);

                CREATE TABLE IF NOT EXISTS consumed_approvals (
                    approval_id TEXT PRIMARY KEY,
                    execution_id TEXT NOT NULL,
                    runbook_id TEXT NOT NULL,
                    step_id TEXT NOT NULL,
                    action_ref TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    decided_by TEXT NOT NULL,
                    decided_at TEXT NOT NULL,
                    consumed_at TEXT NOT NULL
                );
                """
            )

    def save_pipeline_run(self, report: PipelineReport) -> None:
        """Persist or update a pipeline report and its generated runbooks."""

        execution_id = (
            str(report.executor_control_report.execution_report.execution_id)
            if report.executor_control_report is not None
            else None
        )
        now_iso = datetime.now(UTC).isoformat()
        payload_json = report.model_dump_json(exclude_computed_fields=True)

        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO pipeline_runs (
                    run_id,
                    started_at,
                    completed_at,
                    status,
                    execution_id,
                    payload_json,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    started_at = excluded.started_at,
                    completed_at = excluded.completed_at,
                    status = excluded.status,
                    execution_id = excluded.execution_id,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    str(report.run_id),
                    report.started_at.isoformat(),
                    report.completed_at.isoformat(),
                    report.status.value,
                    execution_id,
                    payload_json,
                    now_iso,
                ),
            )

            for runbook in report.runbooks:
                self._conn.execute(
                    """
                    INSERT INTO runbooks (
                        runbook_id,
                        pipeline_run_id,
                        hypothesis_code,
                        status,
                        human_approval_required,
                        generated_at,
                        payload_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(runbook_id) DO UPDATE SET
                        pipeline_run_id = excluded.pipeline_run_id,
                        hypothesis_code = excluded.hypothesis_code,
                        status = excluded.status,
                        human_approval_required = excluded.human_approval_required,
                        generated_at = excluded.generated_at,
                        payload_json = excluded.payload_json
                    """,
                    (
                        str(runbook.runbook_id),
                        str(report.run_id),
                        runbook.hypothesis.code,
                        runbook.status.value,
                        int(runbook.human_approval_required),
                        runbook.generated_at.isoformat(),
                        runbook.model_dump_json(exclude_computed_fields=True),
                    ),
                )

    def get_pipeline_run(self, run_id: UUID) -> PipelineReport | None:
        """Retrieve a stored pipeline report by its run_id."""

        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM pipeline_runs WHERE run_id = ?",
                (str(run_id),),
            ).fetchone()

        if row is None:
            return None
        return PipelineReport.model_validate_json(row["payload_json"])

    def list_pipeline_runs(
        self,
        *,
        limit: int = 50,
        status: PipelineStatus | None = None,
    ) -> list[PipelineReport]:
        """List stored pipeline reports ordered newest first."""

        if limit <= 0:
            raise ValueError("limit must be a positive integer.")

        with self._lock:
            if status is None:
                rows = self._conn.execute(
                    """
                    SELECT payload_json
                    FROM pipeline_runs
                    ORDER BY started_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT payload_json
                    FROM pipeline_runs
                    WHERE status = ?
                    ORDER BY started_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (status.value, limit),
                ).fetchall()

        return [PipelineReport.model_validate_json(row["payload_json"]) for row in rows]

    def get_runbook(self, runbook_id: UUID) -> RunbookReport | None:
        """Retrieve a stored runbook by its runbook_id."""

        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM runbooks WHERE runbook_id = ?",
                (str(runbook_id),),
            ).fetchone()

        if row is None:
            return None
        return RunbookReport.model_validate_json(row["payload_json"])

    def get_pipeline_by_runbook(
        self,
        runbook_id: UUID,
    ) -> PipelineReport | None:
        """Retrieve the parent pipeline report containing a runbook."""

        with self._lock:
            row = self._conn.execute(
                """
                SELECT p.payload_json
                FROM pipeline_runs AS p
                INNER JOIN runbooks AS r ON r.pipeline_run_id = p.run_id
                WHERE r.runbook_id = ?
                """,
                (str(runbook_id),),
            ).fetchone()

        if row is None:
            return None
        return PipelineReport.model_validate_json(row["payload_json"])

    def list_runbooks(
        self,
        *,
        status: RunbookStatus | None = None,
        limit: int = 50,
    ) -> list[RunbookReport]:
        """List stored runbooks ordered newest first."""

        if limit <= 0:
            raise ValueError("limit must be a positive integer.")

        with self._lock:
            if status is None:
                rows = self._conn.execute(
                    """
                    SELECT payload_json
                    FROM runbooks
                    ORDER BY generated_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT payload_json
                    FROM runbooks
                    WHERE status = ?
                    ORDER BY generated_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (status.value, limit),
                ).fetchall()

        return [RunbookReport.model_validate_json(row["payload_json"]) for row in rows]

    def has_consumed(self, approval_id: UUID) -> bool:
        """Check whether an approval ID has already been persisted."""

        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM consumed_approvals WHERE approval_id = ?",
                (str(approval_id),),
            ).fetchone()
        return row is not None

    def try_consume(self, decision: ApprovalDecision) -> bool:
        """Atomically record an approval decision once across restarts."""

        consumed_at = datetime.now(UTC).isoformat()
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT OR IGNORE INTO consumed_approvals (
                    approval_id,
                    execution_id,
                    runbook_id,
                    step_id,
                    action_ref,
                    outcome,
                    decided_by,
                    decided_at,
                    consumed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(decision.approval_id),
                    str(decision.execution_id),
                    str(decision.runbook_id),
                    decision.step_id,
                    decision.action_ref,
                    decision.outcome.value,
                    decision.decided_by,
                    decision.decided_at.isoformat(),
                    consumed_at,
                ),
            )
            return cursor.rowcount == 1

    def close(self) -> None:
        """Close the underlying SQLite connection."""

        with self._lock:
            self._conn.close()

    def __enter__(self) -> "SQLiteStore":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
