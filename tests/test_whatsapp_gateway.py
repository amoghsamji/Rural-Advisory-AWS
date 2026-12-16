"""
Linking WhatsApp by QR code, the on/off switch defaults, and what the public website shows.

1. WhatsApp is switched OFF by default (a linked personal number must not start answering by itself)
2. With the gateway configured, the webhook only accepts posts carrying the gateway token
3. Linking: the instance is created with our webhook (token included), and the QR comes back as an image
4. Only an administrator can ask for the QR or unlink; unlinking also switches the bot off
5. The landing page shows "Open on WhatsApp" only while the bot is on and a phone is linked
"""
import time
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import bot_control
from app.config import settings
from app.db.models import BotControl
from app.db.session import SessionLocal
from app.main import app
from app.whatsapp import gateway
from tests.intake_helpers import login_officer
from tests.test_bot_control import _admin_client


@pytest.fixture
def evolution(monkeypatch):
    monkeypatch.setattr(settings, "EVOLUTION_API_URL", "http://evolution-api:8080")
    monkeypatch.setattr(settings, "EVOLUTION_API_KEY", "test-key")
    monkeypatch.setattr(settings, "EVOLUTION_INSTANCE_NAME", "saathi")
    monkeypatch.setattr(settings, "EVOLUTION_WEBHOOK_URL", "http://rural-advisor:8000/webhook/whatsapp")
    gateway._public_cache.clear()
    yield
    gateway._public_cache.clear()


def _reply(status=200, body=None):
    res = MagicMock(status_code=status, ok=status < 400)
    res.json.return_value = body if body is not None else {}
    res.raise_for_status.side_effect = None if status < 400 else Exception(f"HTTP {status}")
    return res


def _payload(text="hi"):
    return {"event": "messages.upsert", "instance": "saathi",
            "data": {"key": {"remoteJid": f"91{uuid.uuid4().int % 10**10:010d}@s.whatsapp.net", "fromMe": False,
                             "id": uuid.uuid4().hex.upper()},
                     "message": {"conversation": text}, "messageTimestamp": int(time.time())}}


# 1. Off by default
def test_whatsapp_is_off_by_default_telegram_on():
    db = SessionLocal()
    try:
        db.query(BotControl).delete()
        db.commit()
    finally:
        db.close()
    assert not bot_control.is_enabled("whatsapp")
    assert bot_control.is_enabled("telegram")
    bot_control.start_whatsapp()


# 2. Webhook token
def test_webhook_requires_gateway_token_when_evolution_is_configured(evolution):
    client = TestClient(app)
    with patch("app.whatsapp.webhook_handler.process_user_query") as handle:
        assert client.post("/webhook/whatsapp", json=_payload("forged")).status_code == 403
        assert client.post("/webhook/whatsapp?token=wrong", json=_payload("forged")).status_code == 403
        ok = client.post(f"/webhook/whatsapp?token={gateway.webhook_token()}", json=_payload("real"))
    assert ok.status_code == 200
    assert [c.args[1] for c in handle.call_args_list] == ["real"]
    assert gateway.webhook_url() == f"http://rural-advisor:8000/webhook/whatsapp?token={gateway.webhook_token()}"


# 3. Linking creates the instance with our webhook and returns the QR image
def _fake_gateway(calls, state):
    def fake(method):
        def call(url, **kw):
            calls.append((method, url, kw.get("json")))
            if "fetchInstances" in url:
                return _reply(200, [])
            if "connectionState" in url:
                return _reply(200 if state else 404, {"instance": {"state": state}})
            if "instance/connect" in url:
                return _reply(200, {"base64": "data:image/png;base64,AAAA", "code": "2@x", "pairingCode": None})
            return _reply(201, {})
        return call
    return patch("app.whatsapp.gateway.requests.get", side_effect=fake("GET")), \
        patch("app.whatsapp.gateway.requests.post", side_effect=fake("POST"))


def test_qr_creates_instance_with_webhook_and_returns_image(evolution):
    calls = []
    get, post = _fake_gateway(calls, None)  # instance does not exist yet
    with get, post:
        result = gateway.qr()

    assert result == {"state": "connecting", "qr": "data:image/png;base64,AAAA", "pairing_code": None}
    create = next(c for c in calls if c[1].endswith("/instance/create"))
    assert create[2]["instanceName"] == "saathi" and create[2]["integration"] == "WHATSAPP-BAILEYS"
    assert create[2]["webhook"]["url"] == gateway.webhook_url()
    hook = next(c for c in calls if "/webhook/set/saathi" in c[1])
    assert hook[2]["webhook"]["url"] == gateway.webhook_url() and hook[2]["webhook"]["events"] == ["MESSAGES_UPSERT"]


def test_qr_while_pairing_only_reads_the_current_code(evolution):
    """Re-registering the webhook or reconnecting mid-pairing breaks the link: while connecting, only read."""
    calls = []
    get, post = _fake_gateway(calls, "connecting")
    with get, post:
        assert gateway.qr()["qr"] == "data:image/png;base64,AAAA"
    assert [c[0] for c in calls] == ["GET", "GET"]
    assert not any("create" in c[1] or "webhook/set" in c[1] for c in calls)


def test_linked_number_from_instance(evolution):
    inst = [{"name": "saathi", "connectionStatus": "open", "ownerJid": "919876543210@s.whatsapp.net"}]
    with patch("app.whatsapp.gateway.requests.get", return_value=_reply(200, inst)):
        assert gateway.linked_number() == "919876543210"
    inst[0]["connectionStatus"] = "close"
    with patch("app.whatsapp.gateway.requests.get", return_value=_reply(200, inst)):
        assert gateway.linked_number() is None


# 4. Admin only; unlink switches the bot off
def test_qr_and_unlink_are_admin_only(evolution):
    assert TestClient(app).get("/internal/whatsapp/qr").status_code == 401
    officer = TestClient(app)
    login_officer(officer)
    assert officer.get("/internal/whatsapp/qr").status_code == 403
    assert officer.post("/internal/whatsapp/unlink").status_code == 403

    admin = _admin_client()
    with patch("app.whatsapp.gateway.qr", return_value={"state": "open", "number": "919876543210"}):
        assert admin.get("/internal/whatsapp/qr").json() == {"state": "open", "number": "919876543210"}
    bot_control.start_whatsapp()
    with patch("app.whatsapp.gateway.unlink") as unlink, patch("app.whatsapp.gateway.link_state", return_value="close"):
        res = admin.post("/internal/whatsapp/unlink")
    assert res.status_code == 200 and unlink.called
    assert res.json()["whatsapp"]["running"] is False
    bot_control.start_whatsapp()


def test_qr_needs_configured_gateway():
    assert _admin_client().get("/internal/whatsapp/qr").status_code == 400


# 5. Landing page
def test_landing_shows_whatsapp_button_only_when_live(evolution):
    client = TestClient(app)
    with patch("app.whatsapp.gateway.linked_number", return_value="919876543210"):
        bot_control.start_whatsapp()
        live = client.get("/").text
        bot_control.stop_whatsapp()
        off = client.get("/").text
    bot_control.start_whatsapp()
    assert "https://wa.me/919876543210?text=Hi" in live and "Open on WhatsApp" in live and "Live now" in live
    assert "wa.me" not in off and "Ready · switched on for live demos" in off
    assert "{{" not in live and "{{" not in off


# 6. Gateway elsewhere (laptop tunnel): set by an admin, survives a restart, and can be moved back
def test_gateway_location_set_persisted_and_cleared(evolution):
    tunnel, hook = "https://abc-def.trycloudflare.com", "https://site.example/webhook/whatsapp"
    officer = TestClient(app)
    login_officer(officer)
    assert officer.post("/internal/whatsapp/gateway", json={"url": tunnel, "webhook_url": hook}).status_code == 403

    admin = _admin_client()
    assert admin.post("/internal/whatsapp/gateway", json={"url": "ftp://x", "webhook_url": hook}).status_code == 400
    with patch("app.whatsapp.gateway.requests.get", return_value=_reply(404, {})):
        assert admin.post("/internal/whatsapp/gateway", json={"url": tunnel, "webhook_url": hook}).status_code == 400

    welcome = _reply(200, {})
    welcome.text = '{"message":"Welcome to the Evolution API, it is working!"}'
    linked = _reply(200, [{"name": "saathi", "connectionStatus": "open"}])
    with patch("app.whatsapp.gateway.requests.get", side_effect=lambda url, **kw: welcome if url == tunnel + "/" else linked), \
         patch("app.whatsapp.gateway.requests.post", return_value=_reply(201, {})) as post, \
         patch("app.whatsapp.gateway.link_state", return_value="open"):
        res = admin.post("/internal/whatsapp/gateway", json={"url": tunnel + "/", "webhook_url": hook})
    assert res.status_code == 200, res.text
    assert res.json()["whatsapp"]["gateway"] == {"where": "external", "url": tunnel}
    assert settings.EVOLUTION_API_URL == tunnel
    # the linked phone's webhook now points at the public site, with the token
    assert post.call_args.kwargs["json"]["webhook"]["url"] == f"{hook}?token={gateway.webhook_token()}"

    # an app restart re-applies the stored choice
    settings.EVOLUTION_API_URL = "http://evolution-api:8080"
    gateway.load_location()
    assert settings.EVOLUTION_API_URL == tunnel and gateway.location()["where"] == "external"

    with patch("app.whatsapp.gateway.link_state", return_value=None):
        back = admin.delete("/internal/whatsapp/gateway")
    assert back.status_code == 200 and back.json()["whatsapp"]["gateway"]["where"] == "server"
    assert settings.EVOLUTION_API_URL != tunnel
    gateway.load_location()
    assert gateway.location()["where"] == "server"


# 7. Sends ride out a tunnel reconnect (530) but never resend after a read timeout (could duplicate)
def test_send_retries_while_gateway_unreachable_but_not_after_timeout(evolution):
    import requests as rq
    from app.whatsapp import client as wa
    ok = _reply(201, {"key": {"id": "X"}})
    down = _reply(530, {})
    with patch("app.whatsapp.client.time.sleep") as sleep, \
         patch("app.whatsapp.client.requests.post", side_effect=[down, rq.exceptions.ConnectionError("reset"), ok]) as post:
        assert wa.send_whatsapp_text("919999999999", "hello") == {"key": {"id": "X"}}
    assert post.call_count == 3 and [c.args[0] for c in sleep.call_args_list] == [3, 6]

    with patch("app.whatsapp.client.time.sleep"), \
         patch("app.whatsapp.client.requests.post", side_effect=rq.exceptions.ReadTimeout("slow")) as post:
        assert wa.send_whatsapp_text("919999999999", "hello")["success"] is False
    assert post.call_count == 1
