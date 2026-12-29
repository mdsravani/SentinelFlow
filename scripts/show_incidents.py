from app.retrieval import connect

with connect() as conn:
    rows = conn.execute(
        "select service, runbook_slug, status, tokens_used, cache_hit, "
        "duplicates_suppressed, estimated_cost_saved_usd "
        "from incidents order by id"
    ).fetchall()
for row in rows:
    print(row)
print("rows:", len(rows))