"""Optional LLM enrichment for deterministic diagnostic reports."""

from typing import Any, Protocol

from sentinelops.llm.prompts import build_diagnostic_enrichment_messages
from sentinelops.llm.retry import RetryFailedError, RetryPolicy
from sentinelops.llm.runbook_enricher import OllamaChatProtocol
from sentinelops.llm.schemas import (
    get_diagnostic_enrichment_schema,
    parse_diagnostic_enrichment_response,
)
from sentinelops.models.diagnosis import (
    DiagnosticEnrichmentStatus,
    DiagnosticReport,
)
from sentinelops.models.enrichment import DiagnosticEnrichment


class DiagnosticEvidenceProvider(Protocol):
    """Collect optional runtime evidence (logs, state) for a diagnostic report."""

    def collect_for_report(self, report: DiagnosticReport) -> dict[str, Any]: ...


class DiagnosticEnricher:
    """Enrich deterministic diagnostic reports without altering hypotheses."""

    def __init__(
        self,
        client: OllamaChatProtocol,
        *,
        retry_policy: RetryPolicy | None = None,
        evidence_provider: DiagnosticEvidenceProvider | None = None,
    ) -> None:
        self._client = client
        self._retry_policy = retry_policy if retry_policy is not None else RetryPolicy()
        self._evidence_provider = evidence_provider

    async def enrich(
        self,
        report: DiagnosticReport,
    ) -> DiagnosticReport:
        """Enrich findings or fall back cleanly while preserving deterministic data."""

        if report.diagnostic_status != "findings" or not report.hypotheses:
            return report

        evidence_context: dict[str, Any] | None = None
        if self._evidence_provider is not None:
            try:
                evidence_context = self._evidence_provider.collect_for_report(report)
            except Exception as exc:
                evidence_context = {"error": f"{type(exc).__name__}: {exc}"[:300]}

        messages = build_diagnostic_enrichment_messages(
            report,
            evidence_context=evidence_context,
        )
        schema = get_diagnostic_enrichment_schema()

        attempts_used = 0

        async def request_enrichment(attempt: int) -> DiagnosticEnrichment:
            nonlocal attempts_used
            attempts_used = attempt

            content = await self._client.chat(
                messages,
                response_format=schema,
            )
            return parse_diagnostic_enrichment_response(content, report)

        try:
            enrichment = await self._retry_policy.execute(request_enrichment)
        except RetryFailedError as exc:
            error = f"{type(exc.last_error).__name__}: {exc.last_error}"[:1000]
            return self._update_report(
                report,
                status=DiagnosticEnrichmentStatus.FALLBACK,
                attempts=exc.attempts,
                error=error,
            )

        return self._update_report(
            report,
            status=DiagnosticEnrichmentStatus.SUCCESS,
            attempts=attempts_used,
            enrichment=enrichment,
        )

    @staticmethod
    def _update_report(
        report: DiagnosticReport,
        *,
        status: DiagnosticEnrichmentStatus,
        attempts: int,
        enrichment: DiagnosticEnrichment | None = None,
        error: str | None = None,
    ) -> DiagnosticReport:
        """Create a validated copy while preserving deterministic hypotheses."""

        data = report.model_dump(mode="python")
        data.update(
            {
                "enrichment_status": status,
                "enrichment_attempts": attempts,
                "enrichment": enrichment,
                "enrichment_error": error,
            }
        )
        return DiagnosticReport.model_validate(data)
