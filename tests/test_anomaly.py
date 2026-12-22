import random

from app.anomaly import AnomalyDetector
from app.schemas import TelemetryEvent
from scripts.simulator import baseline_event, scenario_a, scenario_b, scenario_c


def to_event(raw: dict) -> TelemetryEvent:
    return TelemetryEvent(**raw)


def warmed_detector() -> AnomalyDetector:
    detector = AnomalyDetector()
    for _ in range(300):
        raw, _ = baseline_event()
        detector.evaluate(to_event(raw))
    return detector


def test_filter_precision_and_recall():
    random.seed(42)
    detector = warmed_detector()

    incidents = {"A": scenario_a, "B": scenario_b, "C": scenario_c}
    caught = missed = false_alarms = jitter_ignored = 0

    # Mixed stream: 500 normal-ish events with 20 of each failure scenario inside.
    stream = [baseline_event() for _ in range(500)]
    for make in incidents.values():
        stream.extend(make() for _ in range(20))
    random.shuffle(stream)

    for raw, label in stream:
        verdict = detector.evaluate(to_event(raw))
        is_incident = label in incidents
        if is_incident and verdict.is_anomaly:
            caught += 1
        elif is_incident:
            missed += 1
        elif verdict.is_anomaly:
            false_alarms += 1
        elif verdict.reason == "jitter_ignored":
            jitter_ignored += 1

    recall = caught / (caught + missed)
    precision = caught / (caught + false_alarms)
    print(f"recall={recall:.2f} precision={precision:.2f} jitter_ignored={jitter_ignored}")
    assert recall == 1.0
    assert precision == 1.0


def test_silent_slowdown_is_caught():
    detector = warmed_detector()
    slow = TelemetryEvent(
        service="payment-gateway", endpoint="/api/v1/checkout",
        status_code=200, latency_ms=900,
    )
    verdict = detector.evaluate(slow)
    assert verdict.is_anomaly and verdict.reason == "latency_outlier"


def test_jitter_is_not_flagged():
    detector = warmed_detector()
    jitter = TelemetryEvent(
        service="payment-gateway", endpoint="/api/v1/checkout",
        status_code=200, latency_ms=120,
    )
    assert not detector.evaluate(jitter).is_anomaly


def test_errors_flagged_even_during_warmup():
    detector = AnomalyDetector()  # empty window: no Z-score available
    err = TelemetryEvent(
        service="order-service", endpoint="/api/v1/orders",
        status_code=500, latency_ms=400, error_message="pool exhausted",
    )
    assert detector.evaluate(err).is_anomaly


def test_outages_do_not_poison_the_baseline():
    random.seed(7)
    detector = warmed_detector()
    for _ in range(200):
        raw, _ = scenario_a()
        detector.evaluate(to_event(raw))
    slow = TelemetryEvent(
        service="payment-gateway", endpoint="/api/v1/checkout",
        status_code=200, latency_ms=900,
    )
    assert detector.evaluate(slow).is_anomaly