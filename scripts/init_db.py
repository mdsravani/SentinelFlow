import psycopg

from app.config import get_settings

SQL = """
create extension if not exists vector;

create table if not exists runbooks (
    id serial primary key,
    slug text unique not null,
    title text not null,
    content text not null,
    embedding vector(768)
);

create table if not exists incidents (
    id bigserial primary key,
    event_id text unique not null,
    signature text not null,
    service text not null,
    endpoint text not null,
    status_code int not null,
    latency_ms double precision not null,
    error_message text,
    runbook_slug text,
    status text not null,
    diagnosis jsonb,
    tokens_used int not null default 0,
    cache_hit boolean not null default false,
    estimated_cost_saved_usd numeric(10, 6) not null default 0,
    created_at timestamptz not null default now()
);

create index if not exists incidents_signature_idx on incidents (signature);
"""

with psycopg.connect(get_settings().database_url, connect_timeout=30, prepare_threshold=None) as conn:
    conn.execute(SQL)
    conn.commit()
    rows = conn.execute(
        "select table_name from information_schema.tables "
        "where table_schema = 'public' and table_name in ('runbooks', 'incidents') order by 1"
    ).fetchall()
print("tables:", [r[0] for r in rows])