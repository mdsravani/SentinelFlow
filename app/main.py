import asyncio
import logging
import secrets
import threading
from contextlib import asynccontextmanager
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from redis.exceptions import ResponseError

from app.config import get_settings
from app.retrieval import connect
from app.schemas import TelemetryEvent
from app.worker import GROUP, STREAM, run_forever

MAXLEN = 10_000


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    app.state.redis = aioredis.from_url(
        settings.upstash_redis_url,
        decode_responses=True,
        socket_timeout=30,
        socket_connect_timeout=30,
    )
    app.state.stop = threading.Event()
    app.state.worker_status = {"state": "disabled"}
    if settings.run_worker:
        threading.Thread(
            target=run_forever,
            args=(app.state.stop, app.state.worker_status),
            daemon=True,
            name="sentinel-worker",
        ).start()
    yield
    app.state.stop.set()
    await app.state.redis.aclose()


app = FastAPI(title="SentinelFlow", lifespan=lifespan)


def require_api_key(x_api_key: Annotated[str, Header()] = "") -> None:
    expected = get_settings().ingest_api_key
    if expected and not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="invalid or missing API key")


@app.get("/health")
async def health(request: Request):
    return {"status": "ok", "redis": await request.app.state.redis.ping()}


@app.post("/ingest", status_code=202, dependencies=[Depends(require_api_key)])
async def ingest(event: TelemetryEvent, request: Request):
    msg_id = await request.app.state.redis.xadd(
        STREAM, {"payload": event.model_dump_json()}, maxlen=MAXLEN, approximate=True
    )
    return {"accepted": True, "event_id": event.event_id, "stream_id": msg_id}


def _incident_totals() -> dict:
    with connect() as conn:
        row = conn.execute(
            "select count(*), count(*) filter (where status <> 'OK'), "
            "count(*) filter (where cache_hit), coalesce(sum(tokens_used), 0), "
            "coalesce(sum(duplicates_suppressed), 0), "
            "coalesce(sum(estimated_cost_saved_usd), 0) from incidents"
        ).fetchone()
    return {
        "incidents": row[0],
        "degraded": row[1],
        "cache_hits": row[2],
        "tokens_used": int(row[3]),
        "duplicates_suppressed": int(row[4]),
        "estimated_cost_saved_usd": float(row[5]),
    }


@app.get("/stats")
async def stats(request: Request):
    r = request.app.state.redis
    stream_length = await r.xlen(STREAM)
    try:
        pending = (await r.xpending(STREAM, GROUP))["pending"]
    except ResponseError:
        pending = 0  # the consumer group doesn't exist yet
    totals = await asyncio.to_thread(_incident_totals)
    return {
        "worker": {"state": request.app.state.worker_status.get("state")},
        "stream_length": stream_length,
        "pending": pending,
        **totals,
    }