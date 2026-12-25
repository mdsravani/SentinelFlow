import httpx

from app.config import get_settings

key = get_settings().gemini_api_key
assert key, "GEMINI_API_KEY is missing from .env"

resp = httpx.post(
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent",
    headers={"x-goog-api-key": key},
    json={
        "content": {"parts": [{"text": "connection pool exhausted"}]},
        "outputDimensionality": 768,
    },
    timeout=30,
)
print("HTTP status:", resp.status_code)
if resp.status_code == 200:
    print("embedding length:", len(resp.json()["embedding"]["values"]))
else:
    print(resp.text[:300])