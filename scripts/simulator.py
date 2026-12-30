import argparse
import json
import os
import random
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

LABELS_PATH = Path("data/labels.jsonl")

SERVICES = [
    ("payment-gateway", "/api/v1/checkout"),
    ("order-service", "/api/v1/orders"),
    ("catalog-service", "/api/v1/products"),
]


def make_event(service, endpoint, status_code, latency_ms, error_message=None) -> dict:
    return {
        "event_id": str(uuid4()),
        "timestamp": datetime.now(UTC).isoformat(),
        "service": service,
        "endpoint": endpoint,
        "status_code": status_code,
        "latency_ms": latency_ms,
        "error_message": error_message,
    }


def baseline_event() -> tuple[dict, str]:
    """Scenario D: ~88% healthy traffic, ~12% harmless jitter around 120 ms."""
    service, endpoint = random.choice(SERVICES)
    if random.random() < 0.88:
        latency = round(random.uniform(35, 60), 1)
        return make_event(service, endpoint, 200, latency), "D_NORMAL"
    latency = round(random.gauss(120, 6), 1)
    return make_event(service, endpoint, 200, latency), "D_JITTER"


def scenario_a() -> tuple[dict, str]:
    """Cascading downstream timeout on payment-gateway."""
    event = make_event(
        "payment-gateway",
        "/api/v1/checkout",
        504,
        round(random.uniform(950, 1200), 1),
        "Gateway Timeout: upstream bank API did not respond; database lock wait exceeded",
    )
    return event, "A"


def scenario_b() -> tuple[dict, str]:
    """Database connection pool exhaustion on order-service."""
    event = make_event(
        "order-service",
        "/api/v1/orders",
        500,
        round(random.uniform(300, 700), 1),
        "psycopg.OperationalError: remaining connection slots are reserved "
        "for non-replication superuser connections",
    )
    return event, "B"


def scenario_c() -> tuple[dict, str]:
    """Cache stampede and memory eviction on catalog-service."""
    event = make_event(
        "catalog-service",
        "/api/v1/products",
        random.choice([429, 503]),
        round(random.uniform(400, 900), 1),
        "Cache hit rate dropped sharply; read replica CPU at 97 percent; request rejected",
    )
    return event, "C"


BURSTS = {"A": scenario_a, "B": scenario_b, "C": scenario_c}


def run(generator, count: int, base_url: str, dry_run: bool) -> None:
    LABELS_PATH.parent.mkdir(exist_ok=True)
    counts: Counter = Counter()
    statuses: Counter = Counter()
    #client = None if dry_run else httpx.Client(timeout=30)
    client = None if dry_run else httpx.Client(
        timeout=30, headers={"X-API-Key": os.getenv("INGEST_API_KEY", "")}
    )
    try:
        with LABELS_PATH.open("a", encoding="utf-8") as labels:
            for _ in range(count):
                event, label = generator()
                if client:
                    resp = client.post(f"{base_url}/ingest", json=event)
                    statuses[resp.status_code] += 1
                labels.write(json.dumps({"event_id": event["event_id"], "label": label}) + "\n")
                counts[label] += 1
    finally:
        if client:
            client.close()
    print("labels generated:", dict(counts))
    if not dry_run:
        print("HTTP status codes:", dict(statuses))


def main() -> None:
    parser = argparse.ArgumentParser(description="SentinelFlow telemetry simulator")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--dry-run", action="store_true", help="generate without sending")
    parser.add_argument("--seed", type=int, default=None)
    sub = parser.add_subparsers(dest="mode", required=True)

    base = sub.add_parser("baseline", help="Scenario D normal traffic")
    base.add_argument("--count", type=int, default=100)

    burst = sub.add_parser("burst", help="failure burst")
    burst.add_argument("scenario", choices=BURSTS.keys())
    burst.add_argument("--count", type=int, default=20)

    args = parser.parse_args()
    if args.seed is not None:
        random.seed(args.seed)

    generator = baseline_event if args.mode == "baseline" else BURSTS[args.scenario]
    run(generator, args.count, args.url, args.dry_run)


if __name__ == "__main__":
    main()