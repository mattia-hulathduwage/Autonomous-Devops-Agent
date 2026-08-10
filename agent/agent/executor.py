"""
The only code in the whole system that actually touches a container. It mirrors
the Hub's whitelist on purpose (defense in depth / least privilege): even if the
Hub were compromised or buggy and sent an action string outside this set, the
agent refuses to run it rather than trusting the Hub blindly.
"""
import logging

import docker
from docker.errors import DockerException, NotFound

logger = logging.getLogger(__name__)

_CLEAR_CACHE_CMD = "sh -c \"rm -rf /tmp/* 2>/dev/null; true\""
_CLEANUP_DISK_CMD = "sh -c \"find /var/log -type f -mtime +1 -delete 2>/dev/null; rm -rf /tmp/* 2>/dev/null; true\""


def _restart_container(container) -> str:
    container.restart(timeout=10)
    return "container restarted"


def _clear_cache(container) -> str:
    result = container.exec_run(_CLEAR_CACHE_CMD)
    return f"exec exit_code={result.exit_code}"


def _cleanup_disk(container) -> str:
    result = container.exec_run(_CLEANUP_DISK_CMD)
    return f"exec exit_code={result.exit_code}"


_ACTIONS = {
    "restart_container": _restart_container,
    "clear_cache": _clear_cache,
    "cleanup_disk": _cleanup_disk,
}


def execute(client: docker.DockerClient, container_name: str, action: str) -> tuple[bool, str]:
    handler = _ACTIONS.get(action)
    if handler is None:
        logger.error("refusing to execute non-whitelisted action %r", action)
        return False, f"action '{action}' is not in the agent's whitelist; refused"

    try:
        container = client.containers.get(container_name)
    except NotFound:
        return False, f"container '{container_name}' no longer exists"

    try:
        detail = handler(container)
        logger.info("executed %s on %s -> %s", action, container_name, detail)
        return True, detail
    except DockerException as e:
        logger.exception("execution of %s on %s failed", action, container_name)
        return False, str(e)
