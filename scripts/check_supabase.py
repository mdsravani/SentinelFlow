import time

import psycopg

from app.config import get_settings


def main() -> None:
    t0 = time.perf_counter()
    with psycopg.connect(
        get_settings().database_url,
        connect_timeout=10,
        prepare_threshold=None,
    ) as conn:
        print(f"[OK] Connected ({(time.perf_counter() - t0) * 1000:.0f} ms)")

        with conn.cursor() as cur:
            cur.execute("select version()")
            print("[OK]", cur.fetchone()[0][:60])

            cur.execute("create extension if not exists vector")
            cur.execute("select extversion from pg_extension where extname = 'vector'")
            print(f"[OK] pgvector version: {cur.fetchone()[0]}")

            cur.execute("select '[1,2,3]'::vector <=> '[1,2,4]'::vector")
            print(f"[OK] cosine distance sample: {cur.fetchone()[0]:.5f}")

        conn.commit()

    print("\nSupabase + pgvector checks passed.")


if __name__ == "__main__":
    main()