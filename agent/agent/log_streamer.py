"""Live log streaming for the dashboard's log viewer.

The Hub can't reach the Docker Engine on this host (the agent is pull-only, no
inbound ports), so live logs flow the same way commands do: the agent asks the
Hub which containers someone is currently viewing, follows those containers'
log streams (`docker logs -f` equivalent), and pushes new lines up in small
batches. When nobody is viewing a container any more, the Hub stops listing it
and the follower here is torn down.
"""

import logging
import threading
import time

import docker
from docker.errors import NotFound

from agent import hub_client
from agent.config import settings

logger = logging.getLogger(__name__)

_SYNC_INTERVAL_SECONDS = 1.0
_INITIAL_TAIL_LINES = 200
_MAX_LINES_PER_FLUSH = 500
_REATTACH_DELAY_SECONDS = 2.0
_ATTACH_GRACE_SECONDS = 3.0  # report a silent container as attached after this long


class _Follower:
    """Follows one container's log stream on its own thread and buffers lines
    until the manager loop flushes them to the Hub."""

    def __init__(self, name: str):
        self.name = name
        self._lock = threading.Lock()
        self._pending: list[str] = []
        self._partial = ""
        self._reset = True  # first flush tells the Hub to start a fresh buffer
        self._created = time.monotonic()
        self._stopped = threading.Event()
        self._stream = None
        self._thread = threading.Thread(target=self._run, name=f"logs-{name}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopped.set()
        stream = self._stream
        if stream is not None:
            try:
                stream.close()  # unblocks the iterator in _run
            except Exception:
                pass

    def drain(self) -> tuple[list[str], bool]:
        with self._lock:
            # Hold back the "attached" signal until there are lines to show, so the
            # viewer goes straight from loading to logs. The grace period covers
            # containers that have no output at all.
            waited = time.monotonic() - self._created
            if self._reset and not self._pending and waited < _ATTACH_GRACE_SECONDS:
                return [], False
            lines, self._pending = self._pending[:_MAX_LINES_PER_FLUSH], self._pending[_MAX_LINES_PER_FLUSH:]
            reset, self._reset = self._reset, False
        return lines, reset

    def _push(self, chunk: bytes) -> None:
        text = self._partial + chunk.decode("utf-8", errors="replace")
        *complete, self._partial = text.split("\n")
        if complete:
            with self._lock:
                self._pending.extend(line.rstrip("\r") for line in complete)

    def _run(self) -> None:
        # A dedicated client per follower: the docker SDK's HTTP session isn't
        # meant to be shared across threads, and the main loop is using its own.
        client = docker.from_env()
        since: int | None = None
        try:
            while not self._stopped.is_set():
                try:
                    container = client.containers.get(self.name)
                    if since is None:
                        self._stream = container.logs(stream=True, follow=True, tail=_INITIAL_TAIL_LINES)
                    else:
                        self._stream = container.logs(stream=True, follow=True, since=since)
                    for chunk in self._stream:
                        if self._stopped.is_set():
                            break
                        self._push(chunk)
                except NotFound:
                    pass  # container removed; keep retrying in case it's recreated with the same name
                except Exception as e:
                    # Broad on purpose: on Windows the named-pipe transport raises
                    # pywintypes.error (not an OSError) when the stream is closed or
                    # Docker Desktop restarts. Letting it escape would kill this thread
                    # while the manager still thinks the follower is alive.
                    if not self._stopped.is_set():
                        logger.debug("log stream for %s interrupted: %s", self.name, e)
                finally:
                    self._stream = None

                # The follow stream ends when the container stops. Re-attach after a
                # short wait so a restart shows up, picking up only lines written since.
                if self._partial:
                    with self._lock:
                        self._pending.append(self._partial)
                    self._partial = ""
                since = int(time.time())
                self._stopped.wait(_REATTACH_DELAY_SECONDS)
        finally:
            client.close()


class LogStreamer:
    """Runs on a background thread for the lifetime of the agent."""

    def __init__(self) -> None:
        self._followers: dict[str, _Follower] = {}
        self._thread = threading.Thread(target=self._run, name="log-streamer", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _run(self) -> None:
        while True:
            started = time.monotonic()
            try:
                self._sync()
            except Exception:
                logger.exception("log streamer sync failed")
            time.sleep(max(0.0, _SYNC_INTERVAL_SECONDS - (time.monotonic() - started)))

    def _sync(self) -> None:
        wanted = hub_client.get_log_subscriptions()
        if wanted is not None:
            wanted = {n for n in wanted if not settings.watched_containers or n in settings.watched_containers}
            for name in list(self._followers):
                if name not in wanted:
                    self._followers.pop(name).stop()
                    logger.info("stopped streaming logs for %s", name)
            for name in wanted:
                if name not in self._followers:
                    self._followers[name] = _Follower(name)
                    logger.info("streaming logs for %s", name)

        for name, follower in list(self._followers.items()):
            lines, reset = follower.drain()
            if lines or reset:
                if not hub_client.push_logs(name, lines, reset):
                    with follower._lock:  # hub unreachable: retry this batch next tick
                        follower._pending[:0] = lines
                        follower._reset = follower._reset or reset
