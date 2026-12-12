import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from sentinelops.agents.diagnostician import DiagnosticianAgent
from sentinelops.llm.diagnostic_enricher import DiagnosticEnricher
from sentinelops.llm.retry import RetryPolicy
from sentinelops.models.agent import AnomalyDetectionReport
from sentinelops.models.anomaly import (
    Anomaly,
    AnomalySeverity,
    DetectionMethod,
    ResourceType,
)
from sentinelops.models.diagnosis import (
    DiagnosticConfidence,
    DiagnosticEnrichmentStatus,
    DiagnosticEvidence,
    DiagnosticEvidenceSource,
    DiagnosticReport,
    IncidentHypothesis,
)
from sentinelops.models.metrics import MetricsSnapshot


class TemporaryClientError(RuntimeError):
    retryable = True


class PermanentClientError(RuntimeError):
    retryable = False


class FakeOllamaClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0
        self.messages = []
        self.schemas = []

    async def chat(self, messages, *, response_format=None):
        self.calls += 1
        self.messages.append(messages)
        self.schemas.append(response_format)

        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def make_diagnostic_report(*, findings: bool = True) -> DiagnosticReport:
    now = datetime.now(UTC)
    hypotheses = []
    if findings:
        anomaly_id = uuid4()
        hypotheses.append(
            IncidentHypothesis(
                code="MEMORY_PRESSURE",
                title="Potential memory pressure",
                summary="Abnormal memory utilization detected.",
                confidence=DiagnosticConfidence.HIGH,
                affected_resources=["container:checkout"],
                anomaly_ids=[anomaly_id],
                evidence=[
                    DiagnosticEvidence(
                        source=DiagnosticEvidenceSource.ANOMALY,
                        description="Memory utilization exceeded its threshold.",
                        anomaly_id=anomaly_id,
                    )
                ],
                recommended_checks=["Inspect container memory metrics."],
            )
        )

    return DiagnosticReport(
        source_run_id=uuid4(),
        execution_status="success",
        diagnostic_status="findings" if findings else "no_anomalies",
        health_status="not_configured",
        started_at=now,
        completed_at=now,
        duration_ms=5.0,
        anomaly_count=1 if findings else 0,
        hypotheses=hypotheses,
    )


def make_valid_response(report: DiagnosticReport) -> str:
    return json.dumps(
        {
            "summary": ("Une pression mémoire élevée a été observée sur le conteneur checkout."),
            "hypothesis_explanations": [
                {
                    "hypothesis_id": str(h.hypothesis_id),
                    "explanation": (
                        "Les métriques mémoire dépassent le seuil configuré sur ce conteneur."
                    ),
                }
                for h in report.hypotheses
            ],
        }
    )


@pytest.mark.asyncio
async def test_diagnostic_enricher_succeeds_and_preserves_hypotheses():
    report = make_diagnostic_report()
    client = FakeOllamaClient([make_valid_response(report)])
    enricher = DiagnosticEnricher(client)

    enriched = await enricher.enrich(report)

    assert client.calls == 1
    assert client.schemas[0] is not None
    assert enriched.enrichment_status == DiagnosticEnrichmentStatus.SUCCESS
    assert enriched.enrichment_attempts == 1
    assert enriched.enrichment is not None
    assert (
        enriched.enrichment.hypothesis_explanations[0].hypothesis_id
        == report.hypotheses[0].hypothesis_id
    )
    assert enriched.hypotheses == report.hypotheses
    assert enriched.run_id == report.run_id


@pytest.mark.asyncio
async def test_diagnostic_enricher_skips_when_no_findings():
    report = make_diagnostic_report(findings=False)
    client = FakeOllamaClient([])
    enricher = DiagnosticEnricher(client)

    result = await enricher.enrich(report)

    assert client.calls == 0
    assert result.enrichment_status == DiagnosticEnrichmentStatus.NOT_REQUESTED


@pytest.mark.asyncio
async def test_diagnostic_enricher_retries_and_falls_back_cleanly():
    report = make_diagnostic_report()
    client = FakeOllamaClient(
        [
            TemporaryClientError("Temporary timeout"),
            "{invalid json",
            json.dumps(
                {
                    "summary": "Synthèse avec un mauvais identifiant.",
                    "hypothesis_explanations": [
                        {
                            "hypothesis_id": str(uuid4()),
                            "explanation": "Identifiant d'hypothèse inconnu.",
                        }
                    ],
                }
            ),
        ]
    )
    enricher = DiagnosticEnricher(
        client,
        retry_policy=RetryPolicy(max_attempts=3, delays_seconds=(0.0, 0.0)),
    )

    result = await enricher.enrich(report)

    assert client.calls == 3
    assert result.enrichment_status == DiagnosticEnrichmentStatus.FALLBACK
    assert result.enrichment_attempts == 3
    assert result.enrichment is None
    assert "DiagnosticEnrichmentValidationError" in (result.enrichment_error or "")
    assert result.hypotheses == report.hypotheses


@pytest.mark.asyncio
async def test_diagnostic_enricher_stops_on_permanent_error():
    report = make_diagnostic_report()
    client = FakeOllamaClient([PermanentClientError("HTTP 400 Bad Request")])
    enricher = DiagnosticEnricher(
        client,
        retry_policy=RetryPolicy(max_attempts=3, delays_seconds=(0.0, 0.0)),
    )

    result = await enricher.enrich(report)

    assert client.calls == 1
    assert result.enrichment_status == DiagnosticEnrichmentStatus.FALLBACK
    assert result.enrichment_attempts == 1


@pytest.mark.asyncio
async def test_diagnostician_agent_runs_optional_enricher():
    now = datetime.now(UTC)
    anomaly_report = AnomalyDetectionReport(
        execution_status="success",
        started_at=now,
        completed_at=now,
        duration_ms=5.0,
        metrics_snapshot=MetricsSnapshot(),
        anomalies=[
            Anomaly(
                resource_type=ResourceType.CONTAINER,
                resource_name="checkout",
                metric_name="memory_utilization_ratio",
                observed_value=0.92,
                threshold_value=0.80,
                detection_method=DetectionMethod.THRESHOLD,
                severity=AnomalySeverity.HIGH,
                message="Memory exceeded 80%.",
            )
        ],
    )

    class FakeEnricher:
        def __init__(self) -> None:
            self.calls = 0

        async def enrich(self, report: DiagnosticReport) -> DiagnosticReport:
            self.calls += 1
            return DiagnosticEnricher._update_report(
                report,
                status=DiagnosticEnrichmentStatus.SUCCESS,
                attempts=1,
                enrichment=json.loads(make_valid_response(report)),
            )

    fake_enricher = FakeEnricher()
    agent = DiagnosticianAgent(enricher=fake_enricher)

    result = await agent.run(anomaly_report)

    assert fake_enricher.calls == 1
    assert result.enrichment_status == DiagnosticEnrichmentStatus.SUCCESS
    assert result.enrichment is not None


@pytest.mark.asyncio
async def test_diagnostic_enricher_forwards_evidence_context_and_parses_rca():
    report = make_diagnostic_report()
    payload = json.dumps(
        {
            "summary": "Checkout container shows memory pressure.",
            "hypothesis_explanations": [
                {
                    "hypothesis_id": str(report.hypotheses[0].hypothesis_id),
                    "explanation": "Memory exceeded the configured threshold alongside OOM logs.",
                }
            ],
            "root_cause_analysis": "Likely memory leak or under-provisioned limit on checkout.",
            "evidence_correlations": ["OOMKilled=true aligns with high memory metric."],
            "additional_checks": ["Review heap allocation trends before restart."],
        }
    )
    client = FakeOllamaClient([payload])

    class FakeEvidenceProvider:
        def collect_for_report(self, diag_report):
            return {"checkout": {"oom_killed": True, "log_tail": ["fatal: out of memory"]}}

    enricher = DiagnosticEnricher(client, evidence_provider=FakeEvidenceProvider())
    enriched = await enricher.enrich(report)

    assert "container_evidence" in client.messages[0][1]["content"]
    assert "fatal: out of memory" in client.messages[0][1]["content"]
    assert enriched.enrichment is not None
    assert "memory leak" in (enriched.enrichment.root_cause_analysis or "")
    assert enriched.enrichment.evidence_correlations == [
        "OOMKilled=true aligns with high memory metric."
    ]
    assert enriched.enrichment.additional_checks == [
        "Review heap allocation trends before restart."
    ]
