import argparse
import logging
import socket

import redis
from pydantic import ValidationError

from app.anomaly import AnomalyDetector
from app.config import get_settings
from app.dedup import claim_incident, error_signature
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


def handle_batch(
    r: redis.Redis, messages: list, detector: AnomalyDetector, ack: bool = True
) -> tuple[int, int, int, int]:
    """Validate, filter, dedup, then acknowledge the whole batch with one command."""
    ok = bad = flagged = escalated = 0
    ack_ids = []
    for msg_id, fields in messages:
        try:
            event = TelemetryEvent.model_validate_json(fields["payload"])
            verdict = detector.evaluate(event)
            ok += 1
            if verdict.is_anomaly:
                flagged += 1
                sig = error_signature(event)
                if claim_incident(r, sig):
                    escalated += 1
                    z = "n/a" if verdict.z_score is None else f"{verdict.z_score:.1f}"
                    log.warning(
                        "ESCALATE sig=%s %s %s status=%d latency=%.0fms reason=%s z=%s",
                        sig, event.service, event.endpoint, event.status_code,
                        event.latency_ms, verdict.reason, z,
                    )
                    # Next milestones: runbook retrieval and the LLM plug in here.
        except (ValidationError, KeyError) as exc:
            bad += 1
            log.warning("poison message %s skipped: %s", msg_id, exc)
        ack_ids.append(msg_id)
    if ack and ack_ids:
        r.xack(STREAM, GROUP, *ack_ids)
    return ok, bad, flagged, escalated


def drain_pending(
    r: redis.Redis, detector: AnomalyDetector
) -> tuple[int, int, int, int]:
    """Finish messages delivered to us earlier but never acknowledged."""
    total = [0, 0, 0, 0]
    while True:
        resp = r.xreadgroup(GROUP, CONSUMER, {STREAM: "0"}, count=BATCH_SIZE)
        if not resp:
            break
        _, messages = resp[0]
        if not messages:
            break
        for i, n in enumerate(handle_batch(r, messages, detector)):
            total[i] += n
    return tuple(total)


def run(once: bool, ack: bool) -> None:
    r = get_client()
    ensure_group(r)
    detector = AnomalyDetector()
    total_ok = total_bad = total_flagged = total_escalated = 0

    if ack:
        ok, bad, flagged, escalated = drain_pending(r, detector)
        if ok or bad:
            log.info("recovered %d pending messages", ok + bad)
        total_ok += ok
        total_bad += bad
        total_flagged += flagged
        total_escalated += escalated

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
            ok, bad, flagged, escalated = handle_batch(r, messages, detector, ack)
            total_ok += ok
            total_bad += bad
            total_flagged += flagged
            total_escalated += escalated
            log.info(
                "batch of %d: %d valid, %d invalid, %d flagged, %d escalated",
                len(messages), ok, bad, flagged, escalated,
            )
            
    except KeyboardInterrupt:
            log.info(
        "done: %d valid, %d invalid, %d flagged, %d escalated",
        total_ok, total_bad, total_flagged, total_escalated,
    
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="SentinelFlow stream worker")
    parser.add_argument("--once", action="store_true", help="exit when the stream is empty")
    parser.add_argument("--no-ack", action="store_true", help="demo only: skip XACK")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(once=args.once, ack=not args.no_ack)


if __name__ == "__main__":
    main()