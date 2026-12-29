import os

import pytest
from eval_cases import CASES

from app.retrieval import connect, incident_text, search

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to run (uses embedding API calls)"
)

MIN_PRECISION = 0.85


def test_retrieval_precision_at_1():
    hits = 0
    misses = []
    with connect() as conn:
        for service, endpoint, status, message, expected in CASES:
            got, distance = search(conn, incident_text(service, endpoint, status, message))
            ok = got == expected
            hits += ok
            print("OK  " if ok else "MISS", f"{distance:.3f}", got, "<-", message[:60])
            if not ok:
                misses.append((expected, got, message))
    precision = hits / len(CASES)
    print(f"retrieval precision@1: {hits}/{len(CASES)} = {precision:.0%}")
    assert precision >= MIN_PRECISION, misses