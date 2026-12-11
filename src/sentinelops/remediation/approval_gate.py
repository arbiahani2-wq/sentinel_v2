"""Human approval validation and one-time approval consumption."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sentinelops.models.execution import (
    ApprovalDecision,
    ApprovalOutcome,
)
from sentinelops.remediation.executor_registry import ExecutionRequest


class ApproverAuthorizer(Protocol):
    """Interface for checking authenticated approver permissions."""

    def is_authorized(self, approver_id: str) -> bool:
        """Return whether the identity can approve remediation actions."""


class ConsumedApprovalStore(Protocol):
    """Persistence interface for one-time human approval consumption."""

    def has_consumed(self, approval_id: UUID) -> bool:
        """Return whether an approval ID has already been consumed."""

    def try_consume(self, decision: ApprovalDecision) -> bool:
        """Atomically record an approval decision if not already consumed."""


class InMemoryConsumedApprovalStore:
    """Default in-memory store for one-time approval consumption."""

    def __init__(self) -> None:
        self._consumed_ids: set[UUID] = set()

    def has_consumed(self, approval_id: UUID) -> bool:
        return approval_id in self._consumed_ids

    def try_consume(self, decision: ApprovalDecision) -> bool:
        if decision.approval_id in self._consumed_ids:
            return False
        self._consumed_ids.add(decision.approval_id)
        return True


class ApprovalGateError(PermissionError):
    """Base error raised when an approval cannot authorize execution."""


class ApprovalRequiredError(ApprovalGateError):
    """Raised when an approval is missing."""


class ApprovalRejectedError(ApprovalGateError):
    """Raised when a human explicitly rejects an operation."""


class ApproverNotAuthorizedError(ApprovalGateError):
    """Raised when the approver lacks permission."""


class ApprovalIntentMismatchError(ApprovalGateError):
    """Raised when the approval does not match the requested operation."""


class ApprovalExpiredError(ApprovalGateError):
    """Raised when an approval is too old or has a future timestamp."""


class ApprovalReplayError(ApprovalGateError):
    """Raised when an approval decision has already been consumed."""


class ApprovalGate:
    """Validate exact human approval before allowing a protected operation."""

    def __init__(
        self,
        authorizer: ApproverAuthorizer,
        *,
        max_age_seconds: int = 900,
        clock: Callable[[], datetime] | None = None,
        consumed_store: ConsumedApprovalStore | None = None,
    ) -> None:
        if (
            not isinstance(max_age_seconds, int)
            or isinstance(max_age_seconds, bool)
            or max_age_seconds <= 0
        ):
            raise ValueError("max_age_seconds must be a positive integer.")

        self._authorizer = authorizer
        self._max_age = timedelta(seconds=max_age_seconds)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._consumed_store: ConsumedApprovalStore = (
            consumed_store if consumed_store is not None else InMemoryConsumedApprovalStore()
        )

    def authorize(
        self,
        request: ExecutionRequest,
        decision: ApprovalDecision | None,
        *,
        approval_required: bool,
    ) -> ApprovalDecision | None:
        """Validate and consume one approval for an exact execution request."""

        if not approval_required:
            if decision is not None:
                raise ApprovalGateError(
                    "An approval was provided for an operation that does not require approval."
                )
            return None

        if decision is None:
            raise ApprovalRequiredError("Human approval is required before execution.")

        if not isinstance(decision, ApprovalDecision):
            raise ApprovalIntentMismatchError("A valid ApprovalDecision is required.")

        expected_identity = (
            request.execution_id,
            request.runbook_id,
            request.step_id,
            request.action_ref,
            request.intent_fingerprint,
        )

        received_identity = (
            decision.execution_id,
            decision.runbook_id,
            decision.step_id,
            decision.action_ref,
            decision.intent_fingerprint,
        )

        if received_identity != expected_identity:
            raise ApprovalIntentMismatchError(
                "Approval does not match the requested execution intent."
            )

        if not self._authorizer.is_authorized(decision.decided_by):
            raise ApproverNotAuthorizedError(f"Approver '{decision.decided_by}' is not authorized.")

        now = self._clock()

        if now.tzinfo is None or now.utcoffset() is None:
            raise ApprovalGateError("Approval gate clock must return a timezone-aware datetime.")

        if decision.decided_at > now:
            raise ApprovalExpiredError("Approval timestamp is in the future.")

        if now - decision.decided_at > self._max_age:
            raise ApprovalExpiredError("Approval has expired.")

        if self._consumed_store.has_consumed(decision.approval_id):
            raise ApprovalReplayError("Approval decision has already been consumed.")

        # Consume both approved and rejected decisions atomically once.
        if not self._consumed_store.try_consume(decision):
            raise ApprovalReplayError("Approval decision has already been consumed.")

        if decision.outcome == ApprovalOutcome.REJECTED:
            raise ApprovalRejectedError("Human approval was rejected.")

        return decision
