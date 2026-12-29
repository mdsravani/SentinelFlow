from app.retrieval import connect

with connect() as conn:
    conn.execute(
        "alter table incidents add column if not exists duplicates_suppressed int not null default 0"
    )
    conn.commit()
    cols = conn.execute(
        "select column_name from information_schema.columns "
        "where table_name = 'incidents' order by ordinal_position"
    ).fetchall()
print([c[0] for c in cols])
def release_incident(r: redis.Redis, signature: str) -> None:
    """Free the claim so a failed escalation can be retried."""
    r.delete(f"{KEY_PREFIX}{signature}")