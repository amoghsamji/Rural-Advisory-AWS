"""
Runs the source check inside the app every SOURCE_CHECK_INTERVAL_HOURS (default weekly) when
SOURCE_CHECK_ENABLED=true, and tells the maintainer when an official page changes.

Alerts go to the log (CloudWatch on AWS) and, when SOURCE_ALERT_TELEGRAM_CHAT_ID is set, to that Telegram chat.
"""
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.config import settings
from app.sources import checker

logger = logging.getLogger("source_scheduler")

_thread: Optional[threading.Thread] = None
_stop = threading.Event()


def _hours_since(iso: Optional[str]) -> float:
    if not iso:
        return float("inf")
    try:
        then = datetime.fromisoformat(iso)
    except ValueError:
        return float("inf")
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).total_seconds() / 3600.0


def format_alert(changes: List[Dict[str, Any]]) -> str:
    lines = ["⚠️ Gram Udyam Saathi source check"]
    for c in changes:
        if c["result"] == checker.RESULT_FACTS_MISSING:
            lines.append(f"• {c['source_id']}: key figures MISSING from the official page; the bot now withholds this "
                         f"scheme's figures. Missing: {c.get('missing_phrases')}. {c.get('url')}")
        elif c["result"] == checker.RESULT_CHANGED_OK:
            lines.append(f"• {c['source_id']}: page wording changed (key figures still present). Please review: {c.get('url')}")
        else:
            lines.append(f"• {c['source_id']}: could not reach the official page ({c.get('error')}). {c.get('url')}")
    lines.append("Re-verify, update the rule file and saved copy, then run scripts/check_sources.py.")
    return "\n".join(lines)


def send_alert(text: str) -> None:
    logger.warning(text)
    chat_id = (settings.SOURCE_ALERT_TELEGRAM_CHAT_ID or "").strip()
    if chat_id and settings.TELEGRAM_BOT_TOKEN:
        try:
            from app.telegram.client import send_telegram_text
            send_telegram_text(chat_id, text)
        except Exception as e:
            logger.error(f"Could not send source alert to Telegram: {e}")


def run_once() -> Dict[str, Any]:
    old = checker.load_report()
    new = checker.run_check(previous=old)
    checker.save_report(new)
    changes = checker.changes_needing_attention(old, new)
    if changes:
        send_alert(format_alert(changes))
    else:
        logger.info("Source check: every watched figure is still on its official page.")
    return new


def _loop(interval_hours: float) -> None:
    # On start-up, check straight away only if the last check is older than the interval
    wait_hours = max(0.0, interval_hours - _hours_since(checker.load_report().get("checked_at")))
    while not _stop.wait(wait_hours * 3600):
        try:
            run_once()
        except Exception as e:  # never let a failed check take the app down
            logger.error(f"Source check failed: {e}")
        wait_hours = interval_hours


def start() -> bool:
    global _thread
    if not settings.SOURCE_CHECK_ENABLED:
        return False
    if _thread and _thread.is_alive():
        return True
    _stop.clear()
    _thread = threading.Thread(target=_loop, args=(float(settings.SOURCE_CHECK_INTERVAL_HOURS),),
                               name="source-check", daemon=True)
    _thread.start()
    logger.info(f"Source check scheduled every {settings.SOURCE_CHECK_INTERVAL_HOURS} hours.")
    return True


def stop() -> None:
    _stop.set()
