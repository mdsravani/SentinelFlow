from app.retrieval import connect, incident_text, search

CASES = [
    ("payment-gateway", "/api/v1/checkout", 504, "Gateway Timeout: upstream bank API did not respond; database lock wait exceeded", "payment-gateway-timeout"),
    ("payment-gateway", "/api/v1/checkout", 504, "upstream timeout waiting for bank, lock contention on payments table", "payment-gateway-timeout"),
    ("order-service", "/api/v1/orders", 500, "psycopg.OperationalError: remaining connection slots are reserved for non-replication superuser connections", "db-connection-pool-exhaustion"),
    ("order-service", "/api/v1/orders", 500, "too many connections, cannot acquire database connection", "db-connection-pool-exhaustion"),
    ("catalog-service", "/api/v1/products", 503, "Cache hit rate dropped sharply; read replica CPU at 97 percent; request rejected", "cache-stampede-eviction"),
    ("catalog-service", "/api/v1/products", 429, "cache evictions spiking, replica overloaded, requests throttled", "cache-stampede-eviction"),
]

hits = 0
with connect() as conn:
    for service, endpoint, status, msg, expected in CASES:
        got, dist = search(conn, incident_text(service, endpoint, status, msg))
        ok = got == expected
        hits += ok
        print("OK  " if ok else "MISS", f"{dist:.3f}", got, "(expected", expected + ")")
print(f"retrieval precision@1: {hits}/{len(CASES)}")