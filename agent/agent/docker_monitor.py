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


@dataclass
class ResourceUsage:
    cpu_percent: float
    memory_percent: float
    memory_usage_mb: float
    # Cumulative byte counters since the container started; the hub turns
    # consecutive samples into per-second rates.
    net_rx_bytes: int | None = None
    net_tx_bytes: int | None = None
    block_read_bytes: int | None = None
    block_write_bytes: int | None = None


def _io_counters(stats: dict) -> tuple[int | None, int | None, int | None, int | None]:
    """Network and disk byte totals, read the way `docker stats` does."""
    rx = tx = None
    networks = stats.get("networks") or {}
    if networks:
        rx = sum(int(n.get("rx_bytes", 0)) for n in networks.values())
        tx = sum(int(n.get("tx_bytes", 0)) for n in networks.values())

    read = write = None
    blkio = (stats.get("blkio_stats") or {}).get("io_service_bytes_recursive")
    if blkio:  # Linux; op names are "Read"/"Write" on cgroup v1 and lowercase on v2
        read = sum(int(e.get("value", 0)) for e in blkio if str(e.get("op", "")).lower() == "read")
        write = sum(int(e.get("value", 0)) for e in blkio if str(e.get("op", "")).lower() == "write")
    elif stats.get("storage_stats"):  # Windows containers
        storage = stats["storage_stats"]
        read = storage.get("read_size_bytes")
        write = storage.get("write_size_bytes")
    elif blkio is not None:  # reported but empty: no disk I/O yet
        read = write = 0

    return rx, tx, read, write


def _resource_usage(container) -> ResourceUsage | None:
    """CPU%/memory and network/disk I/O counters for a single running container,
    computed the same way the `docker stats` CLI does (delta of cgroup counters
    between two samples)."""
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
        mem_usage_mb = max(0.0, (mem_usage - mem_cache) / (1024 * 1024))

        rx, tx, read, write = _io_counters(stats)
        return ResourceUsage(cpu_percent, mem_percent, mem_usage_mb, rx, tx, read, write)
    except (DockerException, KeyError, ZeroDivisionError, TypeError, ValueError):
        return None


def scan(client: docker.DockerClient) -> list[FailingContainer]:
    """Look at every (watched) container on this host and return the ones that
    look broken: exited/dead status, an unhealthy HEALTHCHECK, or CPU/memory usage
    over the configured thresholds (Scope: "Resource Exhaustion")."""
    return scan_and_snapshot(client)[0]


@dataclass
class ContainerSnapshot:
    name: str
    container_id: str
    image: str
    status: str
    cpu_percent: float | None = None
    memory_percent: float | None = None
    memory_usage_mb: float | None = None
    started_at: str | None = None
    health: str | None = None  # healthy/unhealthy/starting; None = no HEALTHCHECK
    net_rx_bytes: int | None = None
    net_tx_bytes: int | None = None
    block_read_bytes: int | None = None
    block_write_bytes: int | None = None


def list_container_snapshots(client: docker.DockerClient) -> list[ContainerSnapshot]:
    """Full inventory of every watched container, healthy or not — feeds the
    dashboard's live status table. Unlike scan(), nothing here is filtered out
    for being fine; that's the point."""
    return scan_and_snapshot(client)[1]


def scan_and_snapshot(client: docker.DockerClient) -> tuple[list[FailingContainer], list[ContainerSnapshot]]:
    """Single pass over every (watched) container that produces both the failure
    list and the full inventory snapshot. scan() and list_container_snapshots()
    used to each make their own independent pass, which meant every running
    container paid for container.stats() (a blocking ~1s call) twice per cycle;
    this fuses them so one cycle only pays it once."""
    failing: list[FailingContainer] = []
    snapshots: list[ContainerSnapshot] = []

    for container in client.containers.list(all=True):
        name = container.name
        if not _is_watched(name):
            continue

        container.reload()
        status = container.status  # running, exited, dead, paused, restarting, created
        health = (container.attrs.get("State", {}).get("Health") or {}).get("Status")  # healthy/unhealthy/None
        image = container.image.tags[0] if container.image.tags else container.image.short_id
        started_at = container.attrs.get("State", {}).get("StartedAt")

        cpu_percent = mem_percent = mem_usage_mb = None
        usage = _resource_usage(container) if status == "running" else None
        if usage is not None:
            cpu_percent, mem_percent, mem_usage_mb = usage.cpu_percent, usage.memory_percent, usage.memory_usage_mb

        snapshots.append(
            ContainerSnapshot(
                name=name,
                container_id=container.short_id,
                image=image,
                status=status,
                cpu_percent=cpu_percent,
                memory_percent=mem_percent,
                memory_usage_mb=mem_usage_mb,
                started_at=started_at,
                # "none" is Docker's way of saying no health check is configured.
                health=health if health != "none" else None,
                net_rx_bytes=usage.net_rx_bytes if usage else None,
                net_tx_bytes=usage.net_tx_bytes if usage else None,
                block_read_bytes=usage.block_read_bytes if usage else None,
                block_write_bytes=usage.block_write_bytes if usage else None,
            )
        )

        signal = None
        if status in _BAD_STATUSES:
            signal = f"status:{status}"
        elif health == "unhealthy":
            signal = "status:unhealthy"
        elif status == "running" and cpu_percent is not None:
            if cpu_percent >= settings.cpu_threshold_percent:
                signal = f"resource:cpu_high ({cpu_percent:.1f}%)"
            elif mem_percent >= settings.memory_threshold_percent:
                signal = f"resource:memory_high ({mem_percent:.1f}%)"

        if signal is None or _debounced(name):
            continue

        failing.append(
            FailingContainer(
                name=name, signal=signal, log_snippet=_tail_logs(container),
                cpu_percent=cpu_percent, memory_percent=mem_percent,
            )
        )
        logger.info("detected failing container %s (%s)", name, signal)

    return failing, snapshots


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
