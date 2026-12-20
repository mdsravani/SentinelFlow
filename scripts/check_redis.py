
import json
import time

import redis

from app.config import get_settings

STREAM = "sentinel:test:stream"
GROUP = "test-group"
CACHE_KEY = "sentinel:test:dedup"


def main() -> None:
    r = redis.Redis.from_url(
        get_settings().upstash_redis_url,
        decode_responses=True,
        socket_timeout=10,
    )

    t0 = time.perf_counter()
    assert r.ping() is True
    print(f"[OK] PING  ({(time.perf_counter() - t0) * 1000:.0f} ms round trip)")

    r.delete(STREAM, CACHE_KEY)
    r.xgroup_create(STREAM, GROUP, id="$", mkstream=True)
    event = {"event_id": "evt-001", "service": "payment-gateway", "latency_ms": 1043}
    msg_id = r.xadd(STREAM, {"payload": json.dumps(event)})
    print(f"[OK] XADD  -> {msg_id}")

    batch = r.xreadgroup(GROUP, "worker-1", {STREAM: ">"}, count=10, block=2000)
    assert batch, "No message delivered"
    _, messages = batch[0]
    got_id, fields = messages[0]
    assert json.loads(fields["payload"])["event_id"] == "evt-001"
    print(f"[OK] XREADGROUP delivered {got_id}")

    pending = r.xpending(STREAM, GROUP)["pending"]
    print(f"[OK] Pending before ack: {pending}")
    r.xack(STREAM, GROUP, got_id)
    print(f"[OK] Pending after ack:  {r.xpending(STREAM, GROUP)['pending']}")

    first = r.set(CACHE_KEY, "incident-123", nx=True, ex=5)
    second = r.set(CACHE_KEY, "incident-456", nx=True, ex=5)
    print(f"[OK] SET NX first={first}, duplicate={second}, ttl={r.ttl(CACHE_KEY)}s")
    assert first is True and second is None

    r.delete(STREAM, CACHE_KEY)
    print("\nRedis checks passed.")


if __name__ == "__main__":
    main()
