import logging
import json
from typing import List, Dict, Any, Optional
from app.config import settings
from app.ai.gemini_client import is_gemini_configured, call_gemini_chat
from app.ai.bedrock_client import is_bedrock_configured, call_bedrock_chat

logger = logging.getLogger("llm_client")

def call_llm_chat(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    response_format: Optional[Dict[str, str]] = None,
    max_retries: int = 3
) -> str:
    """
    LLM caller: Amazon Bedrock first, Google Gemini as fallback.
    Supports JSON mode and multilingual reasoning.
    Returns empty string if unavailable so the caller uses rich deterministic logic.
    """
    if is_bedrock_configured():
        bedrock_result = call_bedrock_chat(
            messages=messages,
            temperature=temperature,
            response_format=response_format,
        )
        if bedrock_result:
            return bedrock_result
        logger.warning("Bedrock returned empty; falling back to Gemini if configured.")

    if is_gemini_configured():
        gemini_result = call_gemini_chat(
            messages=messages,
            temperature=temperature,
            response_format=response_format,
            max_retries=max_retries
        )
        if gemini_result and gemini_result.strip():
            return gemini_result.strip()
        logger.warning("Gemini returned empty or was rate-limited.")

    return ""
