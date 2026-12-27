import math

import httpx

from app.config import get_settings

URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent"
DIMS = 768


def embed(text: str, task_type: str) -> list[float]:
    resp = httpx.post(
        URL,
        headers={"x-goog-api-key": get_settings().gemini_api_key},
        json={
            "content": {"parts": [{"text": text}]},
            "taskType": task_type,
            "outputDimensionality": DIMS,
        },
        timeout=30,
    )
    resp.raise_for_status()
    values = resp.json()["embedding"]["values"]
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]