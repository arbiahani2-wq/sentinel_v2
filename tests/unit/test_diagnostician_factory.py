from datetime import UTC, datetime

import pytest

from sentinelops.agents.diagnostician import DiagnosticianAgent
from sentinelops.agents.factory import create_diagnostician_agent
from sentinelops.core.config import Settings
from sentinelops.llm import DiagnosticEnricher, OllamaClient
from sentinelops.models.agent import AnomalyDetectionReport
from sentinelops.models.health import HealthSnapshot
from sentinelops.models.metrics import MetricsSnapshot


class FakeHealthProvider:
    def __init__(self):
        self.calls = 0

    async def collect(self):
        self.calls += 1
        return HealthSnapshot()


def make_report():
    now = datetime.now(UTC)

    return AnomalyDetectionReport(
        started_at=now,
        completed_at=now,
        duration_ms=1.0,
        metrics_snapshot=MetricsSnapshot(),
        anomalies=[],
    )


def test_factory_creates_diagnostician_without_health_provider():
    agent = create_diagnostician_agent()

    assert isinstance(agent, DiagnosticianAgent)


def test_factory_injects_health_provider():
    provider = FakeHealthProvider()

    agent = create_diagnostician_agent(
        health_provider=provider,
    )

    assert isinstance(agent, DiagnosticianAgent)


@pytest.mark.asyncio
async def test_factory_created_agent_uses_injected_provider():
    provider = FakeHealthProvider()
    agent = create_diagnostician_agent(
        health_provider=provider,
    )

    report = await agent.run(make_report())

    assert provider.calls == 1
    assert report.health_status == "available"
    assert report.diagnostic_status == "no_anomalies"


def test_diagnostician_factory_enables_ollama_when_configured(monkeypatch):
    disabled = Settings(_env_file=None, ollama_enabled=False)
    monkeypatch.setattr(
        "sentinelops.agents.factory.get_settings",
        lambda: disabled,
    )
    assert create_diagnostician_agent()._enricher is None

    flag_off = Settings(_env_file=None, ollama_enabled=True)
    monkeypatch.setattr(
        "sentinelops.agents.factory.get_settings",
        lambda: flag_off,
    )
    assert create_diagnostician_agent()._enricher is None

    enabled = Settings(
        _env_file=None,
        ollama_enabled=True,
        ollama_diagnostic_enabled=True,
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen3.5:2b",
    )
    monkeypatch.setattr(
        "sentinelops.agents.factory.get_settings",
        lambda: enabled,
    )
    agent = create_diagnostician_agent()
    assert isinstance(agent._enricher, DiagnosticEnricher)
    assert isinstance(agent._enricher._client, OllamaClient)
