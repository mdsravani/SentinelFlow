from pathlib import Path

import httpx

from app.config import get_settings

SKIP = ("preview", "exp", "image", "tts", "live", "audio", "thinking",
        "embedding", "vision", "robotics", "computer")

resp = httpx.get(
    "https://generativelanguage.googleapis.com/v1beta/models",
    headers={"x-goog-api-key": get_settings().gemini_api_key},
    params={"pageSize": 100},
    timeout=30,
)
print("HTTP status:", resp.status_code)
resp.raise_for_status()

names = [
    m["name"].removeprefix("models/")
    for m in resp.json().get("models", [])
    if "generateContent" in m.get("supportedGenerationMethods", [])
]
good = [n for n in names if "flash" in n and not any(s in n for s in SKIP)]
lite = [n for n in good if "lite" in n]
candidates = lite or good

print("usable flash models:", candidates)
if not candidates:
    print("none matched. all generateContent models:", names)
    raise SystemExit(1)

pick = sorted(candidates)[-1]
env = Path(".env")
lines = [ln for ln in env.read_text().splitlines() if not ln.startswith("GEMINI_MODEL=")]
lines.append(f"GEMINI_MODEL={pick}")
env.write_text("\n".join(lines) + "\n", encoding="ascii")
print("saved GEMINI_MODEL =", pick)