import httpx

from app.config import get_settings

resp = httpx.get(
    "https://generativelanguage.googleapis.com/v1beta/models",
    headers={"x-goog-api-key": get_settings().gemini_api_key},
    params={"pageSize": 100},
    timeout=30,
)
print("HTTP status:", resp.status_code)
if resp.status_code == 200:
    for m in resp.json().get("models", []):
        if "generateContent" in m.get("supportedGenerationMethods", []):
            print(m["name"].removeprefix("models/"))
else:
    print(resp.text[:300])