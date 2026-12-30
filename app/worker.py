import argparse
import logging
import socket
import threading
from collections import Counter

import redis
from pydantic import ValidationError

from app.anomaly import AnomalyDetector
from app.config import get_settings
from app.dedup import claim_incident, error_signature, release_incident
from app.diagnosis import LLMConfigError
from app.pipeline import Store, escalate, record_suppressed
from app.schemas import TelemetryEvent

STREAM = "sentinel:events"
GROUP = "sentinel-workers"
BATCH_SIZE = 50

log = logging.getLogger("sentinel.worker")


def consumer_name() -> str:
    return get_settings().consumer_name or f"worker-{socket.gethostname()}"


def get_client() -> redis.Redis:
    return redis.Redis.from_url(
        get_settings().upstash_redis_url,
        decode_responses=True,
        socket_timeout=30,
        socket_connect_timeout=30,
    )


def ensure_group(r: redis.Redis) -> None:
    try:
        r.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
        log.info("created consumer group %s", GROUP)
    except redis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def handle_batch(r, store: Store, messages: list, detector: AnomalyDetector,
                 ack: bool = True) -> Counter:
    stats: Counter = Counter()
    dupes: Counter = Counter()
    ack_ids = []
    for msg_id, fields in messages:
        try:
            event = TelemetryEvent.model_validate_json(fields["payload"])
        except (ValidationError, KeyError) as exc:
            stats["invalid"] += 1
            log.warning("poison message %s skipped: %s", msg_id, exc)
            ack_ids.append(msg_id)
            continue
        stats["valid"] += 1
        verdict = detector.evaluate(event)
        if verdict.is_anomaly:
            stats["flagged"] += 1
            sig = error_signature(event)
            if not claim_incident(r, sig):
                stats["suppressed"] += 1
                dupes[sig] += 1
            else:
                try:
                    out = escalate(r, store.conn(), event, sig)
                except LLMConfigError:
                    release_incident(r, sig)
                    raise  # a human must fix the key or model name
                except Exception:
                    log.exception("escalation failed for %s, will retry later", event.event_id)
                    release_incident(r, sig)
                    store.reset()
                    stats["failed"] += 1
                    continue  # not acknowledged: stays pending for a retry
                stats["escalated"] += 1
                stats["degraded"] += out["status"] != "OK"
                stats["cache_hits"] += out["cache_hit"]
                log.warning(
                    "ESCALATE sig=%s %s status=%s runbook=%s tokens=%d cache_hit=%s",
                    sig, event.service, out["status"], out["slug"],
                    out["tokens"], out["cache_hit"],
                )
        ack_ids.append(msg_id)

    for sig, count in dupes.items():
        try:
            record_suppressed(store.conn(), sig, count)
        except Exception:
            store.reset()
            log.exception("could not record %d suppressed duplicates for %s", count, sig)

    if ack and ack_ids:
        r.xack(STREAM, GROUP, *ack_ids)
    return stats


def drain_pending(r, store: Store, detector: AnomalyDetector) -> Counter:
    """Finish messages delivered to us earlier but never acknowledged."""
    total: Counter = Counter()
    while True:
        resp = r.xreadgroup(GROUP, consumer_name(), {STREAM: "0"}, count=BATCH_SIZE)
        if not resp:
            break
        _, messages = resp[0]
        if not messages:
            break
        batch = handle_batch(r, store, messages, detector)
        total.update(batch)
        if batch["failed"]:
            break  # failed messages stay pending, so stop instead of looping forever
    return total


def run(once: bool, ack: bool, stop: threading.Event | None = None) -> None:
    stop = stop or threading.Event()
    block_ms = get_settings().worker_block_ms
    consumer = consumer_name()
    r = get_client()
    ensure_group(r)
    detector = AnomalyDetector()
    store = Store()
    total: Counter = Counter()
    try:
        if ack:
            recovered = drain_pending(r, store, detector)
            if recovered["valid"] or recovered["invalid"]:
                log.info("recovered %d pending messages",
                         recovered["valid"] + recovered["invalid"])
            total.update(recovered)

        log.info("worker %s listening (batch=%d, block=%dms)", consumer, BATCH_SIZE, block_ms)
        while not stop.is_set():
            resp = r.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=BATCH_SIZE, block=block_ms)
            if not resp:
                if once:
                    break
                continue
            _, messages = resp[0]
            batch = handle_batch(r, store, messages, detector, ack)
            total.update(batch)
            log.info("batch of %d: %s", len(messages), dict(batch))
    except KeyboardInterrupt:
        log.info("shutting down")
    finally:
        store.close()
    log.info(
        "done: %d valid, %d invalid, %d flagged, %d escalated, %d suppressed, "
        "%d degraded, %d cache hits, %d failed",
        total["valid"], total["invalid"], total["flagged"], total["escalated"],
        total["suppressed"], total["degraded"], total["cache_hits"], total["failed"],
    )


def run_forever(stop: threading.Event, status: dict) -> None:
    """Keep the worker alive inside the web process and back off after crashes."""
    while not stop.is_set():
        status["state"] = "running"
        try:
            run(once=False, ack=True, stop=stop)
        except LLMConfigError as exc:
            status.update(state="config_error", error=str(exc)[:200])
            log.error("worker stopped, fix the LLM configuration: %s", exc)
            return
        except Exception as exc:
            status.update(state="restarting", error=f"{type(exc).__name__}: {exc}"[:200])
            log.exception("worker crashed, restarting in 10 seconds")
            stop.wait(10)
    status["state"] = "stopped"


def main() -> None:
    parser = argparse.ArgumentParser(description="SentinelFlow stream worker")
    parser.add_argument("--once", action="store_true", help="exit when the stream is empty")
    parser.add_argument("--no-ack", action="store_true", help="demo only: skip XACK")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(once=args.once, ack=not args.no_ack)


if __name__ == "__main__":
    main()