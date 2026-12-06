import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    agent_api_key: str = os.getenv("AGENT_API_KEY", "dev-shared-key-change-me")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    # Tier 2 tries the primary model, then each fallback in order while the
    # previous one is rate-limited or overloaded. Flash Lite first: on the free
    # tier it allows 15 req/min and 500/day, versus 5/min and 20/day for the
    # full Flash model, which an always-on monitor exhausts quickly.
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    gemini_fallback_models: list[str] = [
        m.strip()
        for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.1-flash-lite,gemini-flash-latest").split(",")
        if m.strip()
    ]
    gemini_timeout_seconds: float = float(os.getenv("GEMINI_TIMEOUT_SECONDS", "15"))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./acrwin.db")
    ai_confidence_threshold: float = float(os.getenv("AI_CONFIDENCE_THRESHOLD", "0.75"))
    # First super user, created on startup only if no super user exists yet.
    admin_username: str = os.getenv("ADMIN_USERNAME", "admin")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "")
    session_ttl_hours: int = int(os.getenv("SESSION_TTL_HOURS", "168"))
    # How long container resource history (the charts) is kept in the database.
    stats_retention_days: int = int(os.getenv("STATS_RETENTION_DAYS", "7"))
    heartbeat_stale_seconds: int = 90  # no heartbeat in this long -> agent considered Offline


settings = Settings()
