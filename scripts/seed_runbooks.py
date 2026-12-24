import psycopg

from app.config import get_settings

RUNBOOKS = [
    (
        "payment-gateway-timeout",
        "Payment gateway checkout timeouts (504)",
        """# Payment gateway checkout timeouts (504)
**Symptoms:** /api/v1/checkout latency jumps from ~45 ms to 1000+ ms, HTTP 504 Gateway Timeout.
**Likely cause:** upstream bank API slow or database lock contention on the payments table.
**Steps:**
1. Check upstream bank API status and error rate.
2. Find blocking queries: `SELECT pid, query, wait_event FROM pg_stat_activity WHERE wait_event_type = 'Lock';`
3. Terminate long lock holders: `SELECT pg_terminate_backend(<pid>);`
4. Enable the circuit breaker so checkout fails fast instead of queueing.
**Rollback:** disable the circuit breaker once upstream p95 latency is under 100 ms.""",
    ),
    (
        "db-connection-pool-exhaustion",
        "Database connection pool exhaustion (500)",
        """# Database connection pool exhaustion (500)
**Symptoms:** order-service returns 500 with `OperationalError: remaining connection slots are reserved`.
**Likely cause:** traffic burst or leaked connections used up max_connections.
**Steps:**
1. Count connections: `SELECT count(*), state FROM pg_stat_activity GROUP BY state;`
2. Kill idle-in-transaction sessions: `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction';`
3. Lower the app pool size per instance or put PgBouncer in front of the database.
4. Scale out only after the pool limit is fixed.
**Rollback:** restore the previous pool size after connections stay under 70% of max.""",
    ),
    (
        "cache-stampede-eviction",
        "Cache stampede and memory eviction (429/503)",
        """# Cache stampede and memory eviction (429/503)
**Symptoms:** catalog-service cache hit rate drops suddenly, read replica CPU spikes, 429 and 503 errors.
**Likely cause:** hot keys expired together or the cache evicted entries under memory pressure.
**Steps:**
1. Check cache memory and evictions: `INFO memory` and `INFO stats` (evicted_keys).
2. Warm the hot keys manually or enable request coalescing so one request refills each key.
3. Add random jitter to TTLs so keys do not expire together.
4. Temporarily raise the cache memory limit.
**Rollback:** remove the temporary limit once hit rate is above 90%.""",
    ),
    (
        "disk-space-full",
        "Disk space full on a database or log host",
        """# Disk space full
**Symptoms:** writes fail, `No space left on device`, log rotation stopped.
**Steps:** find large files with `du -sh /var/* | sort -h`, rotate or compress logs, expand the volume.""",
    ),
    (
        "tls-certificate-expiry",
        "TLS certificate expired",
        """# TLS certificate expired
**Symptoms:** clients fail with certificate verify errors, handshake failures.
**Steps:** check expiry with `openssl s_client -connect host:443`, renew the certificate, reload the proxy.""",
    ),
]

with psycopg.connect(get_settings().database_url, connect_timeout=30, prepare_threshold=None) as conn:
    for slug, title, content in RUNBOOKS:
        conn.execute(
            "insert into runbooks (slug, title, content) values (%s, %s, %s) "
            "on conflict (slug) do update set title = excluded.title, content = excluded.content",
            (slug, title, content),
        )
    conn.commit()
    count = conn.execute("select count(*) from runbooks").fetchone()[0]
print("runbooks loaded:", count)