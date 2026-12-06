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
            # The Hub may call Tier 2 (Gemini) inline before answering: up to three
            # model attempts (primary + fallbacks) with their own timeouts.
            timeout=60,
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


def report_containers(snapshots: list) -> None:
    try:
        requests.post(
            f"{settings.hub_url}/api/v1/containers",
            json={
                "agent_id": settings.agent_id,
                "containers": [
                    {
                        "name": s.name,
                        "container_id": s.container_id,
                        "image": s.image,
                        "status": s.status,
                        "cpu_percent": s.cpu_percent,
                        "memory_percent": s.memory_percent,
                        "memory_usage_mb": s.memory_usage_mb,
                        "started_at": s.started_at,
                        "health": s.health,
                        "net_rx_bytes": s.net_rx_bytes,
                        "net_tx_bytes": s.net_tx_bytes,
                        "block_read_bytes": s.block_read_bytes,
                        "block_write_bytes": s.block_write_bytes,
                    }
                    for s in snapshots
                ],
            },
            headers=_headers,
            timeout=10,
        ).raise_for_status()
    except requests.RequestException as e:
        logger.warning("failed to report container inventory: %s", e)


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


def get_log_subscriptions() -> list[str] | None:
    """Container names someone is currently viewing logs for on the dashboard.
    None (not []) on failure, so the caller doesn't tear down live streams just
    because one poll hit a network blip."""
    try:
        r = requests.get(
            f"{settings.hub_url}/api/v1/agents/{settings.agent_id}/log-subscriptions",
            headers=_headers,
            timeout=5,
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        logger.debug("failed to poll log subscriptions: %s", e)
        return None


def push_logs(container_name: str, lines: list[str], reset: bool) -> bool:
    try:
        requests.post(
            f"{settings.hub_url}/api/v1/agents/{settings.agent_id}/logs",
            json={"container_name": container_name, "lines": lines, "reset": reset},
            headers=_headers,
            timeout=5,
        ).raise_for_status()
        return True
    except requests.RequestException as e:
        logger.debug("failed to push logs for %s: %s", container_name, e)
        return False
