from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

BODY = {
    "service": "payment-gateway",
    "endpoint": "/api/v1/checkout",
    "status_code": 504,
    "latency_ms": 1000,
}


def test_ingest_rejects_missing_or_wrong_key(monkeypatch):
    monkeypatch.setenv("UPSTASH_REDIS_URL", "rediss://default:x@localhost:6379")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/db")
    monkeypatch.setenv("INGEST_API_KEY", "secret")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.post("/ingest", json=BODY).status_code == 401
            wrong = client.post("/ingest", json=BODY, headers={"X-API-Key": "nope"})
            assert wrong.status_code == 401
    finally:
        get_settings.cache_clear()