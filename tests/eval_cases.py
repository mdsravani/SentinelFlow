# (service, endpoint, status_code, error_message, expected_runbook_slug)
CASES = [
    # payment gateway timeouts
    ("payment-gateway", "/api/v1/checkout", 504, "Gateway Timeout: upstream bank API did not respond; database lock wait exceeded", "payment-gateway-timeout"),
    ("payment-gateway", "/api/v1/checkout", 504, "upstream timeout waiting for bank, lock contention on payments table", "payment-gateway-timeout"),
    ("payment-gateway", "/api/v1/checkout", 504, "checkout latency 1100 ms, circuit to bank gateway timing out", "payment-gateway-timeout"),
    ("payment-gateway", "/api/v1/charge", 504, "504 from acquiring bank, requests queueing behind blocked transactions", "payment-gateway-timeout"),
    ("payment-gateway", "/api/v1/checkout", 504, "deadlock detected waiting for lock on payments row, request timed out", "payment-gateway-timeout"),
    # connection pool exhaustion
    ("order-service", "/api/v1/orders", 500, "psycopg.OperationalError: remaining connection slots are reserved for non-replication superuser connections", "db-connection-pool-exhaustion"),
    ("order-service", "/api/v1/orders", 500, "too many connections, cannot acquire database connection", "db-connection-pool-exhaustion"),
    ("order-service", "/api/v1/orders", 500, "QueuePool limit of size 20 overflow 10 reached, connection timed out", "db-connection-pool-exhaustion"),
    ("order-service", "/api/v1/orders/create", 500, "FATAL: sorry, too many clients already", "db-connection-pool-exhaustion"),
    ("order-service", "/api/v1/orders", 500, "connection pool exhausted, idle in transaction sessions holding slots", "db-connection-pool-exhaustion"),
    # cache stampede
    ("catalog-service", "/api/v1/products", 503, "Cache hit rate dropped sharply; read replica CPU at 97 percent; request rejected", "cache-stampede-eviction"),
    ("catalog-service", "/api/v1/products", 429, "cache evictions spiking, replica overloaded, requests throttled", "cache-stampede-eviction"),
    ("catalog-service", "/api/v1/products", 503, "thundering herd after hot keys expired at the same time, read replica CPU saturated", "cache-stampede-eviction"),
    ("catalog-service", "/api/v1/search", 429, "memcached evicted keys under memory pressure, hit ratio collapsed", "cache-stampede-eviction"),
    ("catalog-service", "/api/v1/products/42", 503, "cache miss storm overloading replica, requests rejected", "cache-stampede-eviction"),
    # distractors: these must be retrievable too
    ("log-collector", "/var/log/ingest", 500, "OSError: [Errno 28] No space left on device while writing log segment", "disk-space-full"),
    ("postgres-primary", "/wal", 500, "could not write to file: no space left on device, log rotation stopped", "disk-space-full"),
    ("report-service", "/api/v1/export", 500, "disk full on /var, cannot create temp file", "disk-space-full"),
    ("edge-proxy", "/api/v1/health", 503, "SSL certificate verify failed: certificate has expired", "tls-certificate-expiry"),
    ("partner-api", "/api/v1/webhook", 502, "TLS handshake failure, certificate expired, clients cannot connect", "tls-certificate-expiry"),
]