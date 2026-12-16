"""
Managing the WhatsApp gateway (Evolution API): link a phone by QR code, check the link, unlink.

The gateway runs on a private Docker network, so the officer dashboard and scripts/whatsapp.py reach it
through the app (admin-only endpoints) rather than directly.

Evolution posts incoming messages to the app's public /webhook/whatsapp route. The webhook URL we register
carries a secret token derived from EVOLUTION_API_KEY; the webhook rejects Evolution-mode posts without it,
so nobody can make the bot message people by posting fake payloads to the public URL.
"""
import hashlib
import hmac
import logging
import time
from typing import Any, Dict, Optional
from urllib.parse import quote

import requests

from app.config import settings

logger = logging.getLogger("whatsapp_gateway")

EVENTS = ["MESSAGES_UPSERT"]
_TIMEOUT = 8


def configured() -> bool:
    return bool(settings.EVOLUTION_API_URL and settings.EVOLUTION_INSTANCE_NAME and settings.EVOLUTION_API_KEY)


def webhook_token() -> str:
    return hmac.new(settings.EVOLUTION_API_KEY.encode(), b"whatsapp-webhook", hashlib.sha256).hexdigest()[:32]


def token_ok(token: Optional[str]) -> bool:
    return bool(token) and hmac.compare_digest(token, webhook_token())


def webhook_url() -> str:
    base = settings.EVOLUTION_WEBHOOK_URL or f"{settings.BACKEND_INTERNAL_URL.rstrip('/')}/webhook/whatsapp"
    return f"{base}{'&' if '?' in base else '?'}token={webhook_token()}"


def _url(path: str) -> str:
    return f"{settings.EVOLUTION_API_URL.rstrip('/')}/{path}"


def _headers() -> Dict[str, str]:
    return {"apikey": settings.EVOLUTION_API_KEY, "Content-Type": "application/json"}


def _name() -> str:
    return quote(settings.EVOLUTION_INSTANCE_NAME, safe="")


def _instance() -> Optional[Dict[str, Any]]:
    """The instance record from Evolution, or None if it does not exist yet."""
    res = requests.get(_url("instance/fetchInstances"), params={"instanceName": settings.EVOLUTION_INSTANCE_NAME},
                       headers=_headers(), timeout=_TIMEOUT)
    if res.status_code == 404:
        return None
    res.raise_for_status()
    body = res.json()
    items = body if isinstance(body, list) else [body]
    for item in items:
        inst = item.get("instance", item) if isinstance(item, dict) else {}
        if (inst.get("name") or inst.get("instanceName")) == settings.EVOLUTION_INSTANCE_NAME:
            return inst
    return None


def set_webhook() -> None:
    """Point the instance's webhook at the app (with the secret token). Safe to repeat."""
    res = requests.post(_url(f"webhook/set/{_name()}"), headers=_headers(), timeout=_TIMEOUT, json={
        "webhook": {"enabled": True, "url": webhook_url(), "webhookByEvents": False,
                    "webhookBase64": False, "events": EVENTS}})
    res.raise_for_status()


def ensure_instance() -> bool:
    """Create the instance if missing and (re)register its webhook. Returns True if it was just created."""
    created = False
    if _instance() is None:
        res = requests.post(_url("instance/create"), headers=_headers(), timeout=20, json={
            "instanceName": settings.EVOLUTION_INSTANCE_NAME, "integration": "WHATSAPP-BAILEYS", "qrcode": True,
            "webhook": {"url": webhook_url(), "byEvents": False, "base64": False, "events": EVENTS}})
        res.raise_for_status()
        created = True
        logger.info(f"Created Evolution instance {settings.EVOLUTION_INSTANCE_NAME}")
    set_webhook()
    return created


def link_state() -> Optional[str]:
    """'open' (linked), 'connecting' (waiting for the QR scan), 'close', or None if unknown."""
    if not configured():
        return None
    try:
        res = requests.get(_url(f"instance/connectionState/{_name()}"), headers=_headers(), timeout=8)
        return res.json().get("instance", {}).get("state") if res.ok else None
    except Exception:
        return None


def linked_number() -> Optional[str]:
    """Digits of the linked phone number (e.g. 9198xxxxxxxx), or None when no phone is linked."""
    if not configured():
        return None
    try:
        inst = _instance() or {}
    except Exception:
        return None
    if (inst.get("connectionStatus") or inst.get("status")) not in (None, "open"):
        return None
    jid = inst.get("ownerJid") or inst.get("owner") or ""
    digits = "".join(ch for ch in jid.split("@", 1)[0].split(":", 1)[0] if ch.isdigit())
    return digits or None


def qr() -> Dict[str, Any]:
    """
    Start linking: returns {"state": "open"} when a phone is already linked, otherwise
    {"state": "connecting", "qr": "data:image/png;base64,...", "pairing_code": ...}. A QR is valid for ~40 s;
    call again for a fresh one.
    """
    state = link_state()
    if state == "open":
        return {"state": "open", "number": linked_number()}
    if state != "connecting":
        # Only set up while idle: re-registering or reconnecting while the phone is mid-pairing breaks the link
        ensure_instance()
    # While 'connecting', Evolution just returns the current QR without touching the connection
    res = requests.get(_url(f"instance/connect/{_name()}"), headers=_headers(), timeout=20)
    res.raise_for_status()
    body = res.json()
    if body.get("instance", {}).get("state") == "open":
        return {"state": "open", "number": linked_number()}
    image = body.get("base64") or (body.get("qrcode") or {}).get("base64")
    if image and not image.startswith("data:"):
        image = f"data:image/png;base64,{image}"
    return {"state": "connecting", "qr": image, "pairing_code": body.get("pairingCode")}


def unlink() -> None:
    """Log the linked phone out of the gateway. Linking again needs a new QR scan."""
    res = requests.delete(_url(f"instance/logout/{_name()}"), headers=_headers(), timeout=_TIMEOUT)
    if res.status_code not in (200, 201, 400, 404):  # 400/404: nothing was linked
        res.raise_for_status()
    _public_cache.clear()


# ---------- where the gateway runs ----------
# WhatsApp refuses to link a device connecting from a datacenter (AWS) address, so the gateway can run on a
# laptop on a home/mobile connection instead, reached through a tunnel (scripts/whatsapp.py laptop-start).
# The choice is stored in the database and applied at startup, so it survives app restarts.
SETTING_KEY = "whatsapp_gateway"
_server_defaults: Dict[str, str] = {}
_external: Dict[str, Any] = {"active": False}


def _remember_server_defaults() -> None:
    if not _server_defaults:
        _server_defaults.update(url=settings.EVOLUTION_API_URL, webhook_url=settings.EVOLUTION_WEBHOOK_URL)


def _apply(url: str, webhook_url: str, external: bool = True) -> None:
    _external["active"] = external
    settings.EVOLUTION_API_URL = url
    settings.EVOLUTION_WEBHOOK_URL = webhook_url
    _public_cache.clear()


def load_location() -> None:
    """At startup: use the stored gateway location, if an administrator chose one."""
    from sqlalchemy.orm import Session
    from app.db.models import AppSetting
    from app.db.session import engine
    _remember_server_defaults()
    with Session(engine) as db:
        row = db.get(AppSetting, SETTING_KEY)
        if row and row.value.get("url"):
            _apply(row.value["url"], row.value.get("webhook_url", ""))
            logger.info(f"WhatsApp gateway: {row.value['url']} (set by {row.changed_by})")


def _valid_url(url: str) -> bool:
    return url.startswith(("https://", "http://")) and " " not in url and len(url) < 300


def use_gateway(url: str, webhook_url: str, changed_by: Optional[str]) -> None:
    """Point the app at a gateway elsewhere (e.g. a laptop tunnel) and register our webhook there."""
    from sqlalchemy.orm import Session
    from app.db.models import AppSetting
    from app.db.session import engine
    url, webhook_url = url.strip().rstrip("/"), webhook_url.strip()
    if not (_valid_url(url) and _valid_url(webhook_url)):
        raise ValueError("Gateway and webhook URLs must be http(s) URLs.")
    res = requests.get(url + "/", timeout=10)
    if not (res.ok and "evolution" in res.text.lower()):
        raise ValueError(f"No WhatsApp gateway answers at {url} (HTTP {res.status_code}).")
    _remember_server_defaults()
    _apply(url, webhook_url)
    with Session(engine) as db:
        row = db.get(AppSetting, SETTING_KEY) or AppSetting(key=SETTING_KEY, value={})
        row.value = {"url": url, "webhook_url": webhook_url}
        row.changed_by = changed_by
        db.merge(row)
        db.commit()
    if configured() and _instance() is not None:
        set_webhook()  # an already-linked phone keeps delivering to us after the tunnel URL changes
    logger.info(f"WhatsApp gateway moved to {url} by {changed_by}")


def use_server_gateway(changed_by: Optional[str]) -> None:
    """Back to the gateway configured for this server (EVOLUTION_API_URL from the environment)."""
    from sqlalchemy.orm import Session
    from app.db.models import AppSetting
    from app.db.session import engine
    _remember_server_defaults()
    with Session(engine) as db:
        row = db.get(AppSetting, SETTING_KEY)
        if row:
            db.delete(row)
            db.commit()
    _apply(_server_defaults["url"], _server_defaults["webhook_url"], external=False)
    logger.info(f"WhatsApp gateway moved back to the server by {changed_by}")


def location() -> Dict[str, Any]:
    if _external["active"]:
        return {"where": "external", "url": settings.EVOLUTION_API_URL}
    return {"where": "server", "url": None}


# ---------- what the public website shows ----------
_public_cache: Dict[str, Any] = {}
PUBLIC_TTL_SECONDS = 20


def public_status() -> Dict[str, Any]:
    """{"live": bool, "number": str|None}: live when the bot is switched on and a phone is linked. Cached briefly."""
    now = time.time()
    if _public_cache and now - _public_cache["at"] < PUBLIC_TTL_SECONDS:
        return _public_cache["value"]
    from app import bot_control
    number = linked_number() if bot_control.is_enabled("whatsapp") else None
    value = {"live": bool(number), "number": number}
    _public_cache.update(at=now, value=value)
    return value
