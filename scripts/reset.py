from pathlib import Path

import redis

from app.config import get_settings

r = redis.Redis.from_url(
    get_settings().upstash_redis_url,
    decode_responses=True,
    socket_timeout=30,
    socket_connect_timeout=30,
)
keys = ["sentinel:events", *r.scan_iter("sentinel:dedup:*")]
r.delete(*keys)
Path("data/labels.jsonl").unlink(missing_ok=True)
print("stream length:", r.xlen("sentinel:events"))
print("dedup keys left:", len(list(r.scan_iter("sentinel:dedup:*"))))