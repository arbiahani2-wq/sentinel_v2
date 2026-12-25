from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

pytest.importorskip("langgraph")

from sentinelops.core.langgraph_orchestrator import (  # noqa: E402
    LangGraphOrchestrator,
    is_weak_diagnosis,
)


def diagnosis(status, *confidences):
    return SimpleNamespace(
        diagnostic_status=status,
        hypotheses=[SimpleNamespace(confidence=c) for c in confidences],
    )


class Sequence:
    """Return the prepared values in order and count the calls."""

    def __init__(self, *values):
        self.values = list(values)
        self.calls = 0

    async def run(self, *_args, **_kwargs):
        self.calls += 1
        value = self.values[min(self.calls, len(self.values)) - 1]
        if isinstance(value, Exception):
            raise value
        return value


async def run_graph(monkeypatch, diagnoses, detections=("first", "second")):
    built = {}
    monkeypatch.setattr(
        LangGraphOrchestrator, "_resolve_pipeline_status", staticmethod(lambda **_: "ok")
    )
    monkeypatch.setattr(
        LangGraphOrchestrator, "_build_report", staticmethod(lambda **kw: built.update(kw) or built)
    )
    detector = Sequence(*detections)
    diagnostician = Sequence(*diagnoses)
    orchestrator = LangGraphOrchestrator(
        detector, diagnostician, Sequence([]), reobserve_delay_seconds=0
    )
    await orchestrator.run()
    return built, detector


def test_weak_diagnosis_rules():
    assert is_weak_diagnosis(diagnosis("inconclusive"))
    assert is_weak_diagnosis(diagnosis("findings", "low", "low"))
    assert not is_weak_diagnosis(diagnosis("findings", "low", "medium"))
    assert not is_weak_diagnosis(diagnosis("no_anomalies"))


@pytest.mark.asyncio
async def test_clear_diagnosis_observes_once(monkeypatch):
    built, detector = await run_graph(monkeypatch, [diagnosis("findings", "medium")])

    assert detector.calls == 1
    assert built["anomaly_report"] == "first"


@pytest.mark.asyncio
async def test_weak_diagnosis_is_observed_again(monkeypatch):
    better = diagnosis("findings", "high")
    built, detector = await run_graph(monkeypatch, [diagnosis("inconclusive"), better])

    assert detector.calls == 2
    assert built["anomaly_report"] == "second"
    assert built["diagnostic_report"] is better


@pytest.mark.parametrize(
    "second",
    [diagnosis("no_anomalies"), diagnosis("inconclusive"), RuntimeError("down")],
    ids=["spike-gone", "still-weak", "second-look-fails"],
)
@pytest.mark.asyncio
async def test_first_findings_are_kept_and_the_loop_stops(monkeypatch, second):
    first = diagnosis("findings", "low")
    built, detector = await run_graph(monkeypatch, [first, second])

    assert detector.calls == 2
    assert built["anomaly_report"] == "first"
    assert built["diagnostic_report"] is first


@pytest.mark.asyncio
async def test_first_detection_failure_is_reported(monkeypatch):
    built, _ = await run_graph(monkeypatch, [], detections=(RuntimeError("no prometheus"),))

    assert built["error"] == "RuntimeError: no prometheus"
    assert built["started_at"] <= datetime.now(UTC)
