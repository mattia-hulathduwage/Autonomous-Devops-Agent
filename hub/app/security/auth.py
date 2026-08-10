from fastapi import Header, HTTPException, status

from app.config import settings


def require_agent_key(x_api_key: str = Header(default="")) -> None:
    if x_api_key != settings.agent_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing X-API-Key")
