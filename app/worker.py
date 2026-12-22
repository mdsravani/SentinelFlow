import argparse
import logging
import socket

import redis
from pydantic import ValidationError

from app.config import get_settings
from app.schemas import TelemetryEvent

STREAM = "sentinel:events"
GROUP = "sentinel-workers"
CONSUMER = f"worker-{socket.gethostname()}"
BATCH_SIZE = 50
BLOCK_MS = 5000

log = logging.getLogger("sentinel.worker")


def get_client() -> redis.Redis:
    return redis.Redis.from_url(
        get_settings().upstash_redis_url,
        decode_responses=True,
        socket_timeout=30,
        socket_connect_timeout=30,
    )


def ensure_group(r: redis.Redis) -> None:
    """Create the consumer group once. id='0' means: start from the oldest event."""
    try:
        r.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
        log.info("created consumer group %s", GROUP)
    except redis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def handle_batch(r: redis.Redis, messages: list, ack: bool = True) -> tuple[int, int]:
    """Validate each message, then acknowledge the whole batch with one command."""
    ok = bad = 0
    ack_ids = []
    for msg_id, fields in messages:
        try:
            TelemetryEvent.model_validate_json(fields["payload"])
            ok += 1
            # Milestone 2 plugs the anomaly filter in here.
        except (ValidationError, KeyError) as exc:
            bad += 1
            log.warning("poison message %s skipped: %s", msg_id, exc)
        ack_ids.append(msg_id)  # valid or poison, it is finished either way
    if ack and ack_ids:
        r.xack(STREAM, GROUP, *ack_ids)
    return ok, bad


def drain_pending(r: redis.Redis) -> tuple[int, int]:
    """Finish messages delivered to us earlier but never acknowledged."""
    total_ok = total_bad = 0
    while True:
        resp = r.xreadgroup(GROUP, CONSUMER, {STREAM: "0"}, count=BATCH_SIZE)
        if not resp:
            break
        _, messages = resp[0]
        if not messages:
            break
        ok, bad = handle_batch(r, messages)
        total_ok += ok
        total_bad += bad
    return total_ok, total_bad


def run(once: bool, ack: bool) -> None:
    r = get_client()
    ensure_group(r)
    total_ok = total_bad = 0

    if ack:
        ok, bad = drain_pending(r)
        if ok or bad:
            log.info("recovered %d pending messages", ok + bad)
        total_ok += ok
        total_bad += bad

    log.info("worker %s listening (batch=%d)", CONSUMER, BATCH_SIZE)
    try:
        while True:
            resp = r.xreadgroup(
                GROUP, CONSUMER, {STREAM: ">"}, count=BATCH_SIZE, block=BLOCK_MS
            )
            if not resp:
                if once:
                    break
                continue
            _, messages = resp[0]
            ok, bad = handle_batch(r, messages, ack)
            total_ok += ok
            total_bad += bad
            log.info("batch of %d: %d valid, %d invalid", len(messages), ok, bad)
    except KeyboardInterrupt:
        log.info("shutting down")
    log.info("done: %d valid, %d invalid", total_ok, total_bad)


def main() -> None:
    parser = argparse.ArgumentParser(description="SentinelFlow stream worker")
    parser.add_argument("--once", action="store_true", help="exit when the stream is empty")
    parser.add_argument("--no-ack", action="store_true", help="demo only: skip XACK")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(once=args.once, ack=not args.no_ack)


if __name__ == "__main__":
    main()