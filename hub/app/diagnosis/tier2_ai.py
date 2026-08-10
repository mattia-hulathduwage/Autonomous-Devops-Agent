"""
Tier 2: only runs when Tier 1's regex rules don't match. Gemini is shown the log
snippet and the exact list of whitelisted action names (nothing else) and asked
to pick one, with a confidence score and its reasoning.

Design constraint (per the proposal's "Execution Gap" / safety-gate requirement):
the model's output is treated as a *suggestion string to validate*, never as a
command to run. `hub.app.security.whitelist.is_whitelisted()` re-checks the
returned action independently before anything is authorized, and the router
enforces the confidence threshold on top of that. A hallucinated or novel action
name simply fails validation and falls back to manual approval.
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


def _build_prompt(container_name: str, log_snippet: str) -> str:
    actions = "\n".join(f"- {name}: {desc}" for name, desc in WHITELISTED_ACTIONS.items())
    return f"""You are a container remediation diagnostic assistant. A Docker container
named "{container_name}" is failing. Here is a snippet of its logs:

---
{log_snippet[:4000]}
---

Pick EXACTLY ONE action from this fixed list (do not invent a new one):
{actions}

Respond with ONLY a JSON object, no markdown fences, in this exact shape:
{{"action": "<one of the action names above>", "confidence": <0.0-1.0>, "reasoning": "<one sentence>"}}
"""


def diagnose(container_name: str, log_snippet: str) -> AiDiagnosis | None:
    """Returns None if Tier 2 is unavailable (no API key) or the call/parse fails —
    callers must treat None the same as "route to manual approval"."""
    if not settings.gemini_api_key:
        return None

    try:
        import google.generativeai as genai

        genai.configure(api_key=settings.gemini_api_key)
        model = genai.GenerativeModel("gemini-flash-latest")
        response = model.generate_content(_build_prompt(container_name, log_snippet))
        text = response.text.strip().strip("`").removeprefix("json").strip()
        data = json.loads(text)
        return AiDiagnosis(
            action=str(data["action"]),
            confidence=float(data["confidence"]),
            reasoning=str(data["reasoning"]),
        )
    except Exception:
        logger.exception("Tier 2 AI diagnosis failed; falling back to manual approval")
        return None
