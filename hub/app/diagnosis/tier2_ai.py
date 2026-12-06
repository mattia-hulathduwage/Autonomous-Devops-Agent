"""
Tier 2: only runs when Tier 1's regex rules don't match. Gemini is shown the log
snippet and diagnoses the problem freely, naming whatever remediation action fits
best — it is not restricted to the whitelist while reasoning.

Design constraint (per the proposal's "Execution Gap" / safety-gate requirement):
a whitelisted action always executes via its own fixed, hardcoded handler in
agent/executor.py — the model's action name is only ever used to *look up* that
handler, never as something to run. If the diagnosed remedy isn't one of the
whitelisted names, it always falls back to manual approval regardless of
confidence; the model's proposed `command` for that case is only ever executed
after a human reviews and approves it (see api.decide_incident).
"""
import json
import logging
from dataclasses import dataclass

from app.config import settings
from app.security.whitelist import WHITELISTED_ACTIONS

logger = logging.getLogger(__name__)


@dataclass
class AiDiagnosis:
    action: str
    confidence: float
    reasoning: str
    command: str = ""  # only meaningful when `action` isn't a whitelisted name
    fix_description: str = ""  # plain-language summary of the fix, shown to the approver


def _build_prompt(container_name: str, log_snippet: str) -> str:
    known_actions = "\n".join(f"- {name}: {desc}" for name, desc in WHITELISTED_ACTIONS.items())
    return f"""You are a container remediation diagnostic assistant. A Docker container
named "{container_name}" is failing. Here is a snippet of its logs:

---
{log_snippet[-4000:]}
---

Identify the underlying problem and the single best remediation action for it.

These action names are known to be safe to run automatically — prefer one of
these if it genuinely fixes the diagnosed problem:
{known_actions}

If none of them actually address the problem, do not force a fit: instead name
your own concise snake_case action id describing the real remedy, and also give
the exact single POSIX shell command that would perform it inside the container
(it will be shown to a human to review; it only runs if they approve it — never
automatically).

Also describe in one or two plain sentences what the fix changes and any side
effects (restarts, deleted files, downtime), so the reviewer can check that it
matches the command. Describe only what the command really does.

Respond with ONLY a JSON object, no markdown fences, in this exact shape:
{{"action": "<snake_case action id>", "confidence": <0.0-1.0>, "reasoning": "<one sentence>", "fix_description": "<what the fix does, plain language>", "command": "<shell command, or empty string if action is one of the known safe ones above>"}}
"""


def _ask(model_name: str, prompt: str) -> AiDiagnosis:
    import google.generativeai as genai
    from google.api_core import retry as api_retry

    # REST rather than the SDK's default gRPC: on this setup gRPC was markedly
    # slower to both answer and fail, often blowing the timeout.
    genai.configure(api_key=settings.gemini_api_key, transport="rest")
    response = genai.GenerativeModel(model_name).generate_content(
        prompt,
        # Ask for raw JSON so there are no markdown fences or prose to strip.
        generation_config={"response_mime_type": "application/json"},
        # No automatic retries: the SDK otherwise backs off on 429/503 for minutes,
        # which blocks the agent's telemetry request until it times out and the
        # incident is lost. Fail fast instead and let the caller fall back.
        request_options={
            "timeout": settings.gemini_timeout_seconds,
            "retry": api_retry.Retry(predicate=lambda _exc: False),
        },
    )
    text = response.text.strip().strip("`").removeprefix("json").strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        text = text[start : end + 1]
    # strict=False: models sometimes put raw newlines/tabs inside string values
    # (e.g. a multi-line shell command), which strict JSON rejects.
    data = json.loads(text, strict=False)
    return AiDiagnosis(
        action=str(data["action"]),
        confidence=float(data["confidence"]),
        reasoning=str(data["reasoning"]),
        command=str(data.get("command") or ""),  # `or`: a JSON null must not become the text "None"
        fix_description=str(data.get("fix_description") or ""),
    )


def _is_capacity_error(exc: Exception) -> bool:
    """Rate limit (429), overload (503) or timeout: worth trying the fallback model.
    Checked by HTTP status because the SDK raises different exception classes for
    the same condition depending on transport (ResourceExhausted over gRPC,
    TooManyRequests over REST)."""
    import requests

    if isinstance(exc, (requests.Timeout, TimeoutError)):
        return True
    return getattr(exc, "code", None) in (429, 503, 504)


def diagnose(container_name: str, log_snippet: str) -> AiDiagnosis | None:
    """Returns None if Tier 2 is unavailable (no API key) or the call/parse fails —
    callers must treat None the same as "route to manual approval"."""
    if not settings.gemini_api_key:
        return None

    prompt = _build_prompt(container_name, log_snippet)
    models = list(dict.fromkeys([settings.gemini_model, *settings.gemini_fallback_models]))  # dedupe, keep order

    for i, model_name in enumerate(models):
        try:
            result = _ask(model_name, prompt)
            logger.info(
                "Tier 2 diagnosis for %s by %s: %s (confidence %.2f)",
                container_name, model_name, result.action, result.confidence,
            )
            return result
        except Exception as exc:
            if i + 1 < len(models) and _is_capacity_error(exc):
                logger.warning(
                    "Tier 2 model %s unavailable (%s); trying %s", model_name, type(exc).__name__, models[i + 1]
                )
                continue
            first_line = (str(exc).splitlines() or [""])[0][:200]
            logger.warning(
                "Tier 2 AI diagnosis failed on %s (%s: %s); falling back to manual approval",
                model_name, type(exc).__name__, first_line,
            )
            return None
    return None
