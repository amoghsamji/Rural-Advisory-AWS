"""Amazon Bedrock chat client (Converse API).

Primary LLM for advisory text and structured extraction. Credentials come from the
standard AWS chain: the EC2 instance role in production, `aws login` / env vars locally.
"""
import logging
import re
from functools import lru_cache
from typing import Dict, List, Optional

from app.config import settings

logger = logging.getLogger("bedrock_client")


def is_bedrock_configured() -> bool:
    return bool((settings.BEDROCK_MODEL_ID or "").strip()) and settings.LLM_PROVIDER.lower() == "bedrock"


@lru_cache(maxsize=1)
def _client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "bedrock-runtime",
        region_name=settings.AWS_REGION,
        config=Config(retries={"max_attempts": 3, "mode": "adaptive"}, read_timeout=60),
    )


def _strip_code_fence(text: str) -> str:
    m = re.match(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", text, re.DOTALL)
    return m.group(1) if m else text


def call_bedrock_chat(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    response_format: Optional[Dict[str, str]] = None,
    max_tokens: int = 2048,
) -> str:
    """Send OpenAI-style messages to Bedrock. Returns "" on any failure so callers can fall back."""
    if not is_bedrock_configured():
        return ""

    want_json = bool(response_format and response_format.get("type") == "json_object")
    system_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
    if want_json:
        system_parts.append("Respond with a single valid JSON object only. No markdown, no code fences, no prose.")

    # Converse requires alternating user/assistant turns starting with user; merge consecutive same-role turns.
    convo: List[Dict] = []
    for m in messages:
        role = m.get("role", "user")
        if role == "system" or not m.get("content"):
            continue
        role = "assistant" if role == "assistant" else "user"
        if convo and convo[-1]["role"] == role:
            convo[-1]["content"][0]["text"] += "\n\n" + m["content"]
        else:
            convo.append({"role": role, "content": [{"text": m["content"]}]})
    if not convo or convo[0]["role"] != "user":
        convo.insert(0, {"role": "user", "content": [{"text": "Hello"}]})

    kwargs = {
        "modelId": settings.BEDROCK_MODEL_ID.strip(),
        "messages": convo,
        "inferenceConfig": {"temperature": temperature, "maxTokens": max_tokens},
    }
    if system_parts:
        kwargs["system"] = [{"text": "\n\n".join(system_parts)}]

    try:
        resp = _client().converse(**kwargs)
        blocks = resp.get("output", {}).get("message", {}).get("content", [])
        text = "\n".join(b["text"] for b in blocks if "text" in b).strip()
        if want_json:
            text = _strip_code_fence(text)
        return text
    except Exception as e:
        logger.warning(f"Bedrock call to {settings.BEDROCK_MODEL_ID} failed: {e}")
        return ""
