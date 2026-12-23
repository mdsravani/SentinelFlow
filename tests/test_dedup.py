from app.dedup import claim_incident, error_signature
from app.schemas import TelemetryEvent


class FakeRedis:
    def __init__(self):
        self.keys = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.keys:
            return None
        self.keys[key] = value
        return True


def make(status, latency, message):
    return TelemetryEvent(
        service="payment-gateway", endpoint="/api/v1/checkout",
        status_code=status, latency_ms=latency, error_message=message,
    )


def test_numbers_in_message_do_not_change_signature():
    a = make(504, 1043, "Lock wait exceeded after 1043 ms")
    b = make(504, 1187, "Lock wait exceeded after 1187 ms")
    assert error_signature(a) == error_signature(b)


def test_different_root_causes_get_different_signatures():
    a = make(504, 1000, "Gateway Timeout")
    b = make(500, 400, "psycopg.OperationalError: remaining connection slots")
    assert error_signature(a) != error_signature(b)


def test_429_and_503_share_a_signature_only_when_bucketed_alike():
    a = make(503, 500, "cache miss storm")
    b = make(502, 500, "cache miss storm")
    c = make(429, 500, "cache miss storm")
    assert error_signature(a) == error_signature(b)
    assert error_signature(a) != error_signature(c)


def test_storm_claims_once():
    r = FakeRedis()
    sig = error_signature(make(504, 1000, "Gateway Timeout"))
    results = [claim_incident(r, sig) for _ in range(500)]
    assert results.count(True) == 1