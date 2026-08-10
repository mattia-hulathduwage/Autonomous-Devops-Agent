import os
import socket

from dotenv import load_dotenv

load_dotenv()


def _csv(value: str) -> set[str]:
    return {v.strip() for v in value.split(",") if v.strip()}


class Settings:
    hub_url: str = os.getenv("HUB_URL", "http://localhost:8000").rstrip("/")
    api_key: str = os.getenv("AGENT_API_KEY", "dev-shared-key-change-me")
    agent_id: str = os.getenv("AGENT_ID", socket.gethostname())

    poll_interval_seconds: int = int(os.getenv("POLL_INTERVAL_SECONDS", "15"))
    heartbeat_interval_seconds: int = int(os.getenv("HEARTBEAT_INTERVAL_SECONDS", "60"))
    incident_debounce_seconds: int = int(os.getenv("INCIDENT_DEBOUNCE_SECONDS", "90"))
    log_tail_lines: int = int(os.getenv("LOG_TAIL_LINES", "100"))

    watched_containers: set[str] = _csv(os.getenv("WATCHED_CONTAINERS", ""))  # empty = watch all

    # Resource-exhaustion thresholds (Scope: "Resource Exhaustion" / "Disk Capacity")
    cpu_threshold_percent: float = float(os.getenv("CPU_THRESHOLD_PERCENT", "90"))
    memory_threshold_percent: float = float(os.getenv("MEMORY_THRESHOLD_PERCENT", "90"))
    disk_threshold_percent: float = float(os.getenv("DISK_THRESHOLD_PERCENT", "90"))
    disk_watch_path: str = os.getenv("DISK_WATCH_PATH", "C:\\" if os.name == "nt" else "/")


settings = Settings()
