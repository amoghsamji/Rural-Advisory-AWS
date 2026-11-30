"""Bedrock client: message shaping, JSON mode and failure fallback (no network; the boto3 client is stubbed)."""
from unittest.mock import MagicMock, patch

from app.ai import bedrock_client, llm_client
from app.config import settings


def _reply(text):
    return {"output": {"message": {"role": "assistant", "content": [{"text": text}]}}}


def _enable(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "bedrock")
    monkeypatch.setattr(settings, "BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0")


def test_converse_request_shape(monkeypatch):
    _enable(monkeypatch)
    fake = MagicMock()
    fake.converse.return_value = _reply("ನಮಸ್ಕಾರ")
    with patch.object(bedrock_client, "_client", return_value=fake):
        out = bedrock_client.call_bedrock_chat([
            {"role": "system", "content": "You are an advisor."},
            {"role": "user", "content": "first"},
            {"role": "user", "content": "second"},
            {"role": "assistant", "content": "ok"},
            {"role": "user", "content": "third"},
        ], temperature=0.1)
    assert out == "ನಮಸ್ಕಾರ"
    kwargs = fake.converse.call_args.kwargs
    assert kwargs["system"] == [{"text": "You are an advisor."}]
    # consecutive user turns merged, roles alternate starting with user
    assert [m["role"] for m in kwargs["messages"]] == ["user", "assistant", "user"]
    assert kwargs["messages"][0]["content"][0]["text"] == "first\n\nsecond"
    assert kwargs["inferenceConfig"]["temperature"] == 0.1


def test_json_mode_strips_code_fence(monkeypatch):
    _enable(monkeypatch)
    fake = MagicMock()
    fake.converse.return_value = _reply('```json\n{"trade": "dairy"}\n```')
    with patch.object(bedrock_client, "_client", return_value=fake):
        out = bedrock_client.call_bedrock_chat(
            [{"role": "user", "content": "extract"}], response_format={"type": "json_object"}
        )
    assert out == '{"trade": "dairy"}'
    assert "JSON" in fake.converse.call_args.kwargs["system"][0]["text"]


def test_failure_returns_empty_and_llm_client_degrades(monkeypatch):
    _enable(monkeypatch)
    fake = MagicMock()
    fake.converse.side_effect = RuntimeError("ThrottlingException")
    with patch.object(bedrock_client, "_client", return_value=fake):
        assert bedrock_client.call_bedrock_chat([{"role": "user", "content": "hi"}]) == ""
        # Gemini is blanked by conftest, so the caller gets "" and uses deterministic templates
        assert llm_client.call_llm_chat([{"role": "user", "content": "hi"}]) == ""


def test_disabled_provider_skips_bedrock():
    # conftest sets LLM_PROVIDER="none"
    assert bedrock_client.is_bedrock_configured() is False
