import random
import time
from datetime import datetime, timezone


def generate_telemetry_event() -> dict:
    """Simulates a single microservice health log with occasional latency spikes."""
    is_spike = random.random() < 0.20
    latency_ms = random.randint(850, 1200) if is_spike else random.randint(40, 55)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "payment-gateway",
        "endpoint": "/api/v1/checkout",
        "latency_ms": latency_ms,
        "status_code": 504 if is_spike else 200,
    }


if __name__ == "__main__":
    print("SentinelFlow Telemetry Simulator running...\n")
    for i in range(5):
        event = generate_telemetry_event()
        print(f"Event {i + 1}: {event}")
        time.sleep(0.5)
