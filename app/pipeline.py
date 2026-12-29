import redis
from psycopg.types.json import Jsonb

from app.diagnosis import DiagnosisResult, diagnose
from app.retrieval import connect, incident_text, search
from app.schemas import TelemetryEvent

RESULT_PREFIX = "sentinel:result:"
RESULT_TTL_SECONDS = 3600

# FinOps assumptions: state these in the README as estimates, not measurements.
DEFAULT_CALL_TOKENS = 1200
RATE_USD_PER_TOKEN = 0.5625e-6

INSERT_SQL = """
insert into incidents (event_id, signature, service, endpoint, status_code, latency_ms,
    error_message, runbook_slug, status, diagnosis, tokens_used, cache_hit,
    estimated_cost_saved_usd)
values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
on conflict (event_id) do nothing
"""


class Store:
    """Lazy Postgres connection that reconnects after a failure."""

    def __init__(self, connect_fn=connect):
        self._connect = connect_fn
        self._conn = None

    def conn(self):
        if self._conn is None or self._conn.closed:
            self._conn = self._connect()
        return self._conn

    def reset(self) -> None:
        self.close()

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()
        self._conn = None


def escalate(r: redis.Redis, conn, event: TelemetryEvent, sig: str,
             search_fn=search, diagnose_fn=diagnose) -> dict:
    text = incident_text(event.service, event.endpoint, event.status_code, event.error_message)
    cached = r.get(f"{RESULT_PREFIX}{sig}")
    if cached:
        result = DiagnosisResult.model_validate_json(cached)
        cache_hit, tokens = True, 0
        saved = round(DEFAULT_CALL_TOKENS * RATE_USD_PER_TOKEN, 6)
    else:
        slug, _distance = search_fn(conn, text)
        content = conn.execute(
            "select content from runbooks where slug = %s", (slug,)
        ).fetchone()[0]
        result = diagnose_fn(text, slug, content)
        cache_hit, tokens, saved = False, result.tokens_used, 0.0
        if result.status == "OK":
            r.set(f"{RESULT_PREFIX}{sig}", result.model_dump_json(), ex=RESULT_TTL_SECONDS)

    payload = Jsonb(result.model_dump(include={"diagnosis", "fallback_runbook", "reason"}))
    conn.execute(
        INSERT_SQL,
        (event.event_id, sig, event.service, event.endpoint, event.status_code,
         event.latency_ms, event.error_message, result.runbook_slug, result.status,
         payload, tokens, cache_hit, saved),
    )
    conn.commit()
    return {"status": result.status, "slug": result.runbook_slug, "tokens": tokens,
            "cache_hit": cache_hit, "saved": saved}


def record_suppressed(conn, sig: str, count: int) -> None:
    saved = round(count * DEFAULT_CALL_TOKENS * RATE_USD_PER_TOKEN, 6)
    conn.execute(
        "update incidents set duplicates_suppressed = duplicates_suppressed + %s, "
        "estimated_cost_saved_usd = estimated_cost_saved_usd + %s "
        "where id = (select id from incidents where signature = %s "
        "order by created_at desc limit 1)",
        (count, saved, sig),
    )
    conn.commit()