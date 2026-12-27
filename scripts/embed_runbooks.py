from app.embeddings import embed
from app.retrieval import connect

with connect() as conn:
    rows = conn.execute("select slug, content from runbooks order by id").fetchall()
    for slug, content in rows:
        vec = embed(content, "RETRIEVAL_DOCUMENT")
        conn.execute("update runbooks set embedding = %s::vector where slug = %s", (str(vec), slug))
        print("embedded", slug)
    conn.commit()