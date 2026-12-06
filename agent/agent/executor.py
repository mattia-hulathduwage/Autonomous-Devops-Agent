"""
The only code in the whole system that actually touches a container. Whitelisted
actions run via their own fixed handler below, mirroring the Hub's whitelist on
purpose (defense in depth / least privilege).

A non-whitelisted action can still reach here with a `command` attached: that
only happens once a human has approved that exact command via the Hub's
/decision endpoint (see api.decide_incident) — the agent trusts that a command
arriving with a poll response has already been through that human review, and
runs it verbatim via `sh -c`.
"""
import logging
import re

import docker
from docker.errors import DockerException, NotFound

logger = logging.getLogger(__name__)

_CLEAR_CACHE_CMD = "sh -c \"rm -rf /tmp/* 2>/dev/null; true\""
_CLEANUP_DISK_CMD = "sh -c \"find /var/log -type f -mtime +1 -delete 2>/dev/null; rm -rf /tmp/* 2>/dev/null; true\""


_OUTPUT_TAIL_CHARS = 400
# Terminal control sequences (colours, cursor moves) from interactive tools like
# vi/top: unreadable on the dashboard, so drop them along with stray control bytes.
_ANSI_ESCAPES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _exec_outcome(result) -> tuple[bool, str]:
    """A command only counts as a successful fix if it exited 0. Include the tail
    of its output so a failure is explainable from the dashboard."""
    output = _ANSI_ESCAPES.sub("", (result.output or b"").decode("utf-8", errors="replace")).strip()
    detail = f"exec exit_code={result.exit_code}"
    if output:
        detail += f": {output[-_OUTPUT_TAIL_CHARS:]}"
    return result.exit_code == 0, detail


def _restart_container(container) -> tuple[bool, str]:
    container.restart(timeout=10)
    return True, "container restarted"


_COMPOSE_PROJECT_LABEL = "com.docker.compose.project"
_STOPPED_STATUSES = ("exited", "created", "dead")


def _start_dependencies(container) -> tuple[bool, str]:
    """For "connection refused": the container is often fine and the service it
    calls is down. Start any stopped containers in the same Docker Compose project
    (the label Compose puts on every container it creates), then restart this one.
    Only ever starts containers that already exist; never creates or removes any.
    A container outside a Compose project just gets restarted."""
    project = container.labels.get(_COMPOSE_PROJECT_LABEL)
    started: list[str] = []
    failed: list[str] = []
    if project:
        siblings = container.client.containers.list(
            all=True, filters={"label": f"{_COMPOSE_PROJECT_LABEL}={project}"}
        )
        for dep in siblings:
            if dep.id == container.id or dep.status not in _STOPPED_STATUSES:
                continue
            try:
                dep.start()
                started.append(dep.name)
            except DockerException as e:
                logger.warning("could not start dependency %s: %s", dep.name, e)
                failed.append(dep.name)

    container.restart(timeout=10)

    parts = []
    if not project:
        parts.append("not in a Compose project")
    elif not started and not failed:
        parts.append(f"no stopped dependencies in project '{project}'")
    if started:
        parts.append(f"started: {', '.join(started)}")
    if failed:
        parts.append(f"failed to start: {', '.join(failed)}")
    parts.append(f"restarted {container.name}")
    return not failed, "; ".join(parts)


def _clear_cache(container) -> tuple[bool, str]:
    return _exec_outcome(container.exec_run(_CLEAR_CACHE_CMD))


def _cleanup_disk(container) -> tuple[bool, str]:
    return _exec_outcome(container.exec_run(_CLEANUP_DISK_CMD))


def _run_approved_command(container, command: str) -> tuple[bool, str]:
    return _exec_outcome(container.exec_run(["sh", "-c", command]))


_ACTIONS = {
    "restart_container": _restart_container,
    "start_dependencies": _start_dependencies,
    "clear_cache": _clear_cache,
    "cleanup_disk": _cleanup_disk,
}


def execute(client: docker.DockerClient, container_name: str, action: str, command: str = "") -> tuple[bool, str]:
    handler = _ACTIONS.get(action)
    if handler is None and not command:
        logger.error("refusing to execute non-whitelisted action %r with no approved command", action)
        return False, f"action '{action}' is not in the agent's whitelist and no approved command was given; refused"

    try:
        container = client.containers.get(container_name)
    except NotFound:
        return False, f"container '{container_name}' no longer exists"

    try:
        if handler is not None:
            ok, detail = handler(container)
        else:
            logger.warning("executing human-approved non-whitelisted command on %s: %r", container_name, command)
            ok, detail = _run_approved_command(container, command)
        log = logger.info if ok else logger.warning
        log("executed %s on %s -> %s (%s)", action, container_name, "ok" if ok else "FAILED", detail)
        return ok, detail
    except DockerException as e:
        logger.exception("execution of %s on %s failed", action, container_name)
        return False, str(e)
