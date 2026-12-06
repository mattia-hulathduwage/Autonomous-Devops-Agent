import logging
import time

from docker.errors import DockerException

from agent import docker_monitor, executor, hub_client
from agent.log_streamer import LogStreamer
from agent.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    logger.info("ACR-Win agent starting as '%s', hub=%s", settings.agent_id, settings.hub_url)

    try:
        client = docker_monitor.get_client()
        client.ping()
    except DockerException as e:
        logger.error("cannot reach Docker Engine: %s", e)
        logger.error("is Docker Desktop running? on Windows check the whale icon in the tray.")
        raise SystemExit(1)

    while not hub_client.register():
        logger.info("hub not reachable yet, retrying registration in 5s...")
        time.sleep(5)
    logger.info("registered with hub")

    LogStreamer().start()

    last_heartbeat = 0.0

    while True:
        loop_start = time.monotonic()

        if loop_start - last_heartbeat >= settings.heartbeat_interval_seconds:
            hub_client.heartbeat()
            last_heartbeat = loop_start

        try:
            failing, snapshots = docker_monitor.scan_and_snapshot(client)
            failing += docker_monitor.check_host_disk(client)
        except DockerException as e:
            logger.warning("docker scan failed, will retry next cycle: %s", e)
            failing, snapshots = [], None

        if snapshots is not None:
            hub_client.report_containers(snapshots)

        for fc in failing:
            result = hub_client.send_telemetry(fc.name, fc.signal, fc.log_snippet, fc.cpu_percent, fc.memory_percent)
            if result:
                logger.info(
                    "hub diagnosis for %s: tier=%s status=%s action=%s",
                    fc.name, result.get("diagnosis_tier"), result.get("status"), result.get("action"),
                )

        for cmd in hub_client.poll_commands():
            success, detail = executor.execute(client, cmd["container_name"], cmd["action"], cmd.get("command", ""))
            hub_client.report_outcome(cmd["incident_id"], success, detail)

        elapsed = time.monotonic() - loop_start
        time.sleep(max(0.0, settings.poll_interval_seconds - elapsed))


if __name__ == "__main__":
    main()
