import random

from app.anomaly import AnomalyDetector
from app.schemas import TelemetryEvent
from scripts.simulator import baseline_event, scenario_a, scenario_b, scenario_c


def to_event(raw: dict) -> TelemetryEvent:
    return TelemetryEvent(**raw)


def warmed() -> AnomalyDetector:
    detector = AnomalyDetector()
    for _ in range(300):
        raw, _ = baseline_event()
        detector.evaluate(to_event(raw))
    return detector


def run_seed(seed: int) -> tuple[int, int, int, int, int]:
    random.seed(seed)
    detector = warmed()
    makers = {"A": scenario_a, "B": scenario_b, "C": scenario_c}
    stream = [baseline_event() for _ in range(500)]
    for make in makers.values():
        stream.extend(make() for _ in range(20))
    random.shuffle(stream)

    tp = fn = fp = jitter_total = jitter_flagged = 0
    for raw, label in stream:
        verdict = detector.evaluate(to_event(raw))
        incident = label in makers
        if incident and verdict.is_anomaly:
            tp += 1
        elif incident:
            fn += 1
        elif verdict.is_anomaly:
            fp += 1
        if label == "D_JITTER":
            jitter_total += 1
            jitter_flagged += verdict.is_anomaly
    return tp, fn, fp, jitter_total, jitter_flagged


def test_filter_over_ten_random_streams():
    totals = [0, 0, 0, 0, 0]
    for seed in range(1, 11):
        for i, n in enumerate(run_seed(seed)):
            totals[i] += n
    tp, fn, fp, jitter_total, jitter_flagged = totals
    print(
        f"incidents caught {tp}/{tp + fn} | false alarms {fp} | "
        f"jitter events {jitter_total}, flagged {jitter_flagged}"
    )
    assert fn == 0 and fp == 0 and jitter_flagged == 0


def test_silent_slowdowns_are_caught():
    random.seed(99)
    detector = warmed()
    caught = sum(
        detector.evaluate(
            TelemetryEvent(
                service="payment-gateway", endpoint="/api/v1/checkout",
                status_code=200, latency_ms=random.uniform(600, 1200),
            )
        ).is_anomaly
        for _ in range(50)
    )
    assert caught == 50


def test_known_limit_moderate_slowdown_is_ignored():
    """Documented trade-off: a 200 OK under the 500 ms floor is treated as noise."""
    detector = warmed()
    moderate = TelemetryEvent(
        service="payment-gateway", endpoint="/api/v1/checkout",
        status_code=200, latency_ms=300,
    )
    verdict = detector.evaluate(moderate)
    assert not verdict.is_anomaly and verdict.reason == "jitter_ignored"