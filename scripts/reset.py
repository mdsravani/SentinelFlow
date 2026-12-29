from pathlib import Path

import redis

from app.config import get_settings
from app.retrieval import connect

r = redis.Redis.from_url(
    get_settings().upstash_redis_url,
    decode_responses=True,
    socket_timeout=30,
    socket_connect_timeout=30,
)
keys = [
    "sentinel:events",
    *r.scan_iter("sentinel:dedup:*"),
    *r.scan_iter("sentinel:result:*"),
]
r.delete(*keys)
Path("data/labels.jsonl").unlink(missing_ok=True)
with connect() as conn:
    conn.execute("truncate table incidents restart identity")
    conn.commit()
print("stream length:", r.xlen("sentinel:events"))
print("redis keys left:", len(list(r.scan_iter("sentinel:dedup:*"))) + len(list(r.scan_iter("sentinel:result:*"))))