import logging
import time
from dataclasses import dataclass

import docker
import psutil
from docker.errors import DockerException

from agent.config import settings

logger = logging.getLogger(__name__)

_BAD_STATUSES = {"exited", "dead"}
_HOST_DISK_KEY = "__host_disk__"  # debounce key for the host-wide disk check (not a container name)
_last_reported: dict[str, float] = {}  # container/debounce key -> monotonic time we last sent telemetry for it


@dataclass
class FailingContainer:
    name: str
    signal: str
    log_snippet: str
    cpu_percent: float | None = None
    memory_percent: float | None = None


def get_client() -> docker.DockerClient:
    return docker.from_env()


def _is_watched(name: str) -> bool:
    return not settings.watched_containers or name in settings.watched_containers


def _tail_logs(container) -> str:
    try:
        raw = container.logs(tail=settings.log_tail_lines)
        return raw.decode("utf-8", errors="replace")
    except DockerException:
        return ""


def _debounced(name: str) -> bool:
    last = _last_reported.get(name)
    if last is not None and (time.monotonic() - last) < settings.incident_debounce_seconds:
        return True
    _last_reported[name] = time.monotonic()
    return False


def _resource_usage(container) -> tuple[float, float] | None:
    """CPU%/memory% for a single running container, computed the same way the
    `docker stats` CLI does (delta of cgroup counters between two samples)."""
    try:
        stats = container.stats(stream=False)
        cpu_delta = stats["cpu_stats"]["cpu_usage"]["total_usage"] - stats["precpu_stats"]["cpu_usage"]["total_usage"]
        system_delta = stats["cpu_stats"]["system_cpu_usage"] - stats["precpu_stats"].get("system_cpu_usage", 0)
        online_cpus = stats["cpu_stats"].get("online_cpus") or len(
            stats["cpu_stats"]["cpu_usage"].get("percpu_usage") or [1]
        )
        cpu_percent = (cpu_delta / system_delta) * online_cpus * 100.0 if system_delta > 0 and cpu_delta > 0 else 0.0

        mem_usage = stats["memory_stats"].get("usage", 0)
        mem_limit = stats["memory_stats"].get("limit", 0)
        mem_cache = stats["memory_stats"].get("stats", {}).get("cache", 0)
        mem_percent = max(0.0, (mem_usage - mem_cache) / mem_limit * 100.0) if mem_limit else 0.0

        return cpu_percent, mem_percent
    except (DockerException, KeyError, ZeroDivisionError):
        return None


def scan(client: docker.DockerClient) -> list[FailingContainer]:
    """Look at every (watched) container on this host and return the ones that
    look broken: exited/dead status, an unhealthy HEALTHCHECK, or CPU/memory usage
    over the configured thresholds (Scope: "Resource Exhaustion")."""
    failing: list[FailingContainer] = []

    for container in client.containers.list(all=True):
        name = container.name
        if not _is_watched(name):
            continue

        container.reload()
        status = container.status  # running, exited, dead, paused, restarting, created
        health = (container.attrs.get("State", {}).get("Health") or {}).get("Status")  # healthy/unhealthy/None

        cpu_percent = mem_percent = None
        if status in _BAD_STATUSES:
            signal = f"status:{status}"
        elif health == "unhealthy":
            signal = "status:unhealthy"
        elif status == "running":
            usage = _resource_usage(container)
            if usage is None:
                continue
            cpu_percent, mem_percent = usage
            if cpu_percent >= settings.cpu_threshold_percent:
                signal = f"resource:cpu_high ({cpu_percent:.1f}%)"
            elif mem_percent >= settings.memory_threshold_percent:
                signal = f"resource:memory_high ({mem_percent:.1f}%)"
            else:
                continue  # healthy, nothing to do
        else:
            continue

        if _debounced(name):
            continue

        failing.append(
            FailingContainer(
                name=name, signal=signal, log_snippet=_tail_logs(container),
                cpu_percent=cpu_percent, memory_percent=mem_percent,
            )
        )
        logger.info("detected failing container %s (%s)", name, signal)

    return failing


def check_host_disk(client: docker.DockerClient) -> list[FailingContainer]:
    """Host-wide disk capacity check (Scope: "Disk Capacity"). Docker containers
    aren't individually attributable to disk pressure the way CPU/memory are, so
    when the watched drive crosses the threshold we route a cleanup_disk action
    at every currently-running watched container rather than picking one."""
    usage = psutil.disk_usage(settings.disk_watch_path)
    if usage.percent < settings.disk_threshold_percent:
        return []
    if _debounced(_HOST_DISK_KEY):
        return []

    signal = f"resource:disk_full ({usage.percent:.1f}% used on {settings.disk_watch_path})"
    logger.info("host disk pressure detected: %s", signal)
    return [
        FailingContainer(name=c.name, signal=signal, log_snippet="")
        for c in client.containers.list(all=False)  # only running containers can be exec'd into
        if _is_watched(c.name)
    ]


def container_summaries(client: docker.DockerClient) -> list[dict]:
    """Lightweight status list for logging/debugging, not sent anywhere."""
    out = []
    for c in client.containers.list(all=True):
        if _is_watched(c.name):
            out.append({"name": c.name, "status": c.status})
    return out
