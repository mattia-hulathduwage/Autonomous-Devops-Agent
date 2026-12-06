"""
Tier 1: deterministic regex rules for known failure signatures. Cheap, instant,
no external API call, no hallucination risk. Anything that doesn't match falls
through to Tier 2 (AI) or straight to manual approval.
"""
import re
from dataclasses import dataclass


@dataclass
class RuleMatch:
    rule_name: str
    action: str


# Order matters: first match wins. (rule_name, compiled pattern, action)
_RULES: list[tuple[str, re.Pattern, str]] = [
    ("disk_full", re.compile(r"no space left on device|resource:disk_full", re.I), "cleanup_disk"),
    # Usually the *other* side is down (e.g. the database), so start any stopped
    # containers in the same Compose project before restarting this one.
    ("connection_refused", re.compile(r"connection refused|econnrefused", re.I), "start_dependencies"),
    ("segfault", re.compile(r"segmentation fault|sigsegv", re.I), "restart_container"),
    ("java_heap", re.compile(r"outofmemoryerror|java heap space", re.I), "restart_container"),
    ("cpu_exhaustion", re.compile(r"resource:cpu_high", re.I), "restart_container"),
    ("memory_exhaustion", re.compile(r"resource:memory_high", re.I), "restart_container"),
    ("container_crashed", re.compile(r"^status:(exited|dead)", re.I), "restart_container"),
]


def diagnose(signal: str, log_snippet: str) -> RuleMatch | None:
    haystack = f"{signal}\n{log_snippet}"
    for rule_name, pattern, action in _RULES:
        if pattern.search(haystack):
            return RuleMatch(rule_name=rule_name, action=action)
    return None
