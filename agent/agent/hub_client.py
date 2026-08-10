import logging

import requests

from agent.config import settings

logger = logging.getLogger(__name__)

_headers = {"X-API-Key": settings.api_key}


def register() -> bool:
    try:
        r = requests.post(
            f"{settings.hub_url}/api/v1/agents/register",
            json={"agent_id": settings.agent_id, "hostname": settings.agent_id},
            timeout=5,
        )
        r.raise_for_status()
        return True
    except requests.RequestException as e:
        logger.warning("could not register with hub: %s", e)
        return False


def heartbeat() -> None:
    try:
        requests.post(
            f"{settings.hub_url}/api/v1/heartbeat",
            json={"agent_id": settings.agent_id},
            headers=_headers,
            timeout=5,
        ).raise_for_status()
    except requests.RequestException as e:
        logger.warning("heartbeat failed (hub unreachable?): %s", e)


def send_telemetry(
    container_name: str,
    signal: str,
    log_snippet: str,
    cpu_percent: float | None = None,
    memory_percent: float | None = None,
) -> dict | None:
    try:
        r = requests.post(
            f"{settings.hub_url}/api/v1/telemetry",
            json={
                "agent_id": settings.agent_id,
                "container_name": container_name,
                "signal": signal,
                "log_snippet": log_snippet,
                "cpu_percent": cpu_percent,
                "memory_percent": memory_percent,
            },
            headers=_headers,
            timeout=15,
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        logger.warning("failed to send telemetry for %s: %s", container_name, e)
        return None


def poll_commands() -> list[dict]:
    try:
        r = requests.get(
            f"{settings.hub_url}/api/v1/agents/{settings.agent_id}/commands",
            headers=_headers,
            timeout=10,
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        logger.warning("failed to poll commands: %s", e)
        return []


def report_outcome(incident_id: int, success: bool, detail: str) -> None:
    try:
        requests.post(
            f"{settings.hub_url}/api/v1/incidents/{incident_id}/report",
            json={"success": success, "detail": detail},
            headers=_headers,
            timeout=10,
        ).raise_for_status()
    except requests.RequestException as e:
        logger.warning("failed to report outcome for incident %s: %s", incident_id, e)
