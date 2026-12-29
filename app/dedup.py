import hashlib
import re

import redis

from app.schemas import TelemetryEvent

DEDUP_TTL_SECONDS = 300
KEY_PREFIX = "sentinel:dedup:"


def _status_bucket(status_code: int) -> str:
    if status_code == 429:
        return "429"
    if status_code >= 500:
        return "5xx"
    return str(status_code)


def error_signature(event: TelemetryEvent) -> str:
    message = (event.error_message or "latency").lower()
    message = re.sub(r"\d+(\.\d+)?", "N", message)
    message = re.sub(r"\s+", " ", message).strip()
    raw = f"{event.service}|{event.endpoint}|{_status_bucket(event.status_code)}|{message}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def claim_incident(r: redis.Redis, signature: str, ttl: int = DEDUP_TTL_SECONDS) -> bool:
    """True if this is the first event for the signature in the TTL window."""
    return bool(r.set(f"{KEY_PREFIX}{signature}", "1", nx=True, ex=ttl))


def release_incident(r: redis.Redis, signature: str) -> None:
    """Free the claim so a failed escalation can be retried."""
    r.delete(f"{KEY_PREFIX}{signature}")