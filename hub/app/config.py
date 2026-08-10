import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    agent_api_key: str = os.getenv("AGENT_API_KEY", "dev-shared-key-change-me")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./acrwin.db")
    ai_confidence_threshold: float = float(os.getenv("AI_CONFIDENCE_THRESHOLD", "0.75"))
    heartbeat_stale_seconds: int = 90  # no heartbeat in this long -> agent considered Offline


settings = Settings()
