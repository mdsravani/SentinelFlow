from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI, Request

from app.config import get_settings
from app.schemas import TelemetryEvent

STREAM = "sentinel:events"
MAXLEN = 10_000


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = aioredis.from_url(
        get_settings().upstash_redis_url,
        decode_responses=True,
        socket_timeout=30,
        socket_connect_timeout=30,
    )
    yield
    await app.state.redis.aclose()


app = FastAPI(title="SentinelFlow", lifespan=lifespan)


@app.get("/health")
async def health(request: Request):
    return {"status": "ok", "redis": await request.app.state.redis.ping()}


@app.post("/ingest", status_code=202)
async def ingest(event: TelemetryEvent, request: Request):
    msg_id = await request.app.state.redis.xadd(
        STREAM, {"payload": event.model_dump_json()}, maxlen=MAXLEN, approximate=True
    )
    return {"accepted": True, "event_id": event.event_id, "stream_id": msg_id}