import psycopg

from app.config import get_settings
from app.embeddings import embed


def incident_text(service: str, endpoint: str, status_code: int, error_message: str | None) -> str:
    return f"{service} {endpoint} returned {status_code}. {error_message or 'high latency'}"


def top_runbook(conn: psycopg.Connection, query_vec: list[float]) -> tuple[str, float]:
    row = conn.execute(
        "select slug, embedding <=> %s::vector as distance from runbooks "
        "where embedding is not null order by distance limit 1",
        (str(query_vec),),
    ).fetchone()
    return row[0], float(row[1])


def connect() -> psycopg.Connection:
    return psycopg.connect(get_settings().database_url, connect_timeout=30, prepare_threshold=None)


def search(conn: psycopg.Connection, text: str) -> tuple[str, float]:
    return top_runbook(conn, embed(text, "RETRIEVAL_QUERY"))