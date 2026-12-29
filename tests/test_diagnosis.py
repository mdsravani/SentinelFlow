import pytest

from app.diagnosis import CircuitBreaker, LLMConfigError, LLMUnavailable, diagnose

GOOD = '{"root_cause": "Connection slots are exhausted by idle sessions.", "confidence": 0.8, "remediation_commands": ["SELECT 1"]}'


def make_caller(*responses):
    calls = []
    items = list(responses)

    def caller(prompt):
        calls.append(prompt)
        item = items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    caller.calls = calls
    return caller


def run(caller, breaker=None):
    return diagnose("order-service 500", "db-pool", "RUNBOOK TEXT", caller=caller,
                    breaker=breaker or CircuitBreaker())


def test_good_response_is_ok():
    result = run(make_caller((GOOD, 120)))
    assert result.status == "OK"
    assert result.tokens_used == 120
    assert result.diagnosis.confidence == 0.8


def test_malformed_then_good_retries_once_and_sums_tokens():
    caller = make_caller(("not json", 50), (GOOD, 70))
    result = run(caller)
    assert result.status == "OK" and result.tokens_used == 120
    assert len(caller.calls) == 2


def test_always_malformed_falls_back():
    result = run(make_caller(("nope", 10), ("still nope", 10)))
    assert result.status == "DEGRADED_FALLBACK"
    assert result.reason == "invalid_output"
    assert result.fallback_runbook == "RUNBOOK TEXT"


def test_rate_limit_falls_back_with_runbook():
    result = run(make_caller(LLMUnavailable("HTTP 429")))
    assert result.status == "DEGRADED_FALLBACK"
    assert result.runbook_slug == "db-pool"


def test_config_error_is_not_hidden():
    with pytest.raises(LLMConfigError):
        run(make_caller(LLMConfigError("bad model")))


def test_breaker_opens_then_skips_the_llm_then_recovers():
    now = [0.0]
    breaker = CircuitBreaker(threshold=3, cooldown=60, clock=lambda: now[0])
    for _ in range(3):
        run(make_caller(LLMUnavailable("HTTP 429")), breaker)
    caller = make_caller((GOOD, 10))
    assert run(caller, breaker).reason == "circuit_open"
    assert caller.calls == []          # the LLM was never called
    now[0] = 61                        # cooldown passed
    assert run(caller, breaker).status == "OK"