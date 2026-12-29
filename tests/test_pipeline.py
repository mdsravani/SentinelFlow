from app.diagnosis import Diagnosis, DiagnosisResult
from app.pipeline import escalate
from app.schemas import TelemetryEvent


class FakeRedis:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None, nx=False):
        self.data[key] = value
        return True


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConn:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        return FakeResult(("RUNBOOK TEXT",))

    def commit(self):
        pass

    def inserts(self):
        return [p for s, p in self.calls if "insert into incidents" in s]


def make_event(event_id):
    return TelemetryEvent(
        event_id=event_id, service="order-service", endpoint="/api/v1/orders",
        status_code=500, latency_ms=400, error_message="pool exhausted",
    )


def ok_result():
    return DiagnosisResult(
        status="OK", runbook_slug="db-pool", tokens_used=100,
        diagnosis=Diagnosis(
            root_cause="Connection slots are used up by idle sessions.",
            confidence=0.8, remediation_commands=["SELECT 1"],
        ),
    )


def fallback_result():
    return DiagnosisResult(
        status="DEGRADED_FALLBACK", runbook_slug="db-pool",
        fallback_runbook="RUNBOOK TEXT", reason="llm_unavailable: HTTP 429",
    )


SEARCH = lambda conn, text: ("db-pool", 0.1)  # noqa: E731


def test_second_escalation_hits_the_cache_and_skips_the_llm():
    r, conn, calls = FakeRedis(), FakeConn(), []

    def fake_diagnose(text, slug, content):
        calls.append(slug)
        return ok_result()

    first = escalate(r, conn, make_event("evt-00000001"), "sig1", SEARCH, fake_diagnose)
    second = escalate(r, conn, make_event("evt-00000002"), "sig1", SEARCH, fake_diagnose)
    assert first["cache_hit"] is False and first["tokens"] == 100
    assert second["cache_hit"] is True and second["tokens"] == 0 and second["saved"] > 0
    assert len(calls) == 1
    assert len(conn.inserts()) == 2


def test_degraded_results_are_not_cached():
    r, conn, calls = FakeRedis(), FakeConn(), []

    def fake_diagnose(text, slug, content):
        calls.append(slug)
        return fallback_result()

    escalate(r, conn, make_event("evt-00000001"), "sig1", SEARCH, fake_diagnose)
    escalate(r, conn, make_event("evt-00000002"), "sig1", SEARCH, fake_diagnose)
    assert len(calls) == 2
    assert not any(k.startswith("sentinel:result:") for k in r.data)
    assert conn.inserts()[0][8] == "DEGRADED_FALLBACK"