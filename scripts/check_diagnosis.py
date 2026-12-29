from app.diagnosis import diagnose
from app.retrieval import connect, incident_text, search

text = incident_text(
    "order-service", "/api/v1/orders", 500,
    "psycopg.OperationalError: remaining connection slots are reserved for non-replication superuser connections",
)
with connect() as conn:
    slug, dist = search(conn, text)
    content = conn.execute("select content from runbooks where slug = %s", (slug,)).fetchone()[0]

result = diagnose(text, slug, content)
print("runbook:", slug, f"(distance {dist:.3f})")
print("status:", result.status, "| tokens:", result.tokens_used, "| reason:", result.reason)
if result.diagnosis:
    print("root cause:", result.diagnosis.root_cause)
    print("confidence:", result.diagnosis.confidence)
    for cmd in result.diagnosis.remediation_commands:
        print("  $", cmd)