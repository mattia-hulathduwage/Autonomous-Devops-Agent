"""
The command whitelist. This is the single choke point between "something wants a
container fixed" and "a command actually runs on the host" — neither Tier 1 rules
nor the Tier 2 AI ever produce a raw shell string. They can only name one of the
keys below, and the Agent's executor (agent/executor.py) is the only thing that
knows how to turn a key into an actual Docker SDK call.

If a proposed action isn't in this dict, it is never authorized automatically —
full stop, no exceptions — and the incident is routed to manual approval instead.
"""

WHITELISTED_ACTIONS: dict[str, str] = {
    "restart_container": "Restart the container (container.restart())",
    "start_dependencies": (
        "Start any stopped containers in the same Docker Compose project, then restart the container"
    ),
    "clear_cache": "Exec into the container and clear its temp/cache directory",
    "cleanup_disk": "Exec into the container and remove old logs / temp files",
}


def is_whitelisted(action: str) -> bool:
    return action in WHITELISTED_ACTIONS
