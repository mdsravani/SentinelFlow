import redis

from app.config import get_settings
from app.worker import GROUP, STREAM

r = redis.Redis.from_url(
    get_settings().upstash_redis_url,
    decode_responses=True,
    socket_timeout=30,
    socket_connect_timeout=30,
)
print("events in stream:", r.xlen(STREAM))
try:
    print("pending (delivered, not acked):", r.xpending(STREAM, GROUP)["pending"])
except redis.ResponseError:
    print("group not created yet")