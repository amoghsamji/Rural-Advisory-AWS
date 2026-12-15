"""
Source freshness check.

For every source in data/manifests/sources_manifest.json that has an exact official URL and `live_check: true`:
1. Download it (TLS verification always on; a site with a broken certificate is reported as a fetch failure).
2. Compare its SHA-256 with the saved copy, and its normalised text with the saved copy's text.
3. Check that every `watch_phrases` entry (the exact wording that backs a rule value) is still present.

Result per source:
- UNCHANGED: identical to the saved copy, or the same text.
- CHANGED_KEY_FACTS_PRESENT: the page changed but every watched figure is still there (maintainer review only).
- KEY_FACTS_MISSING: a watched figure is gone, so the terms may have changed; the scheme's figures are withheld.
- FETCH_FAILED: the site could not be reached; the previous result and last good check are kept.

The same phrase check runs offline against the saved copies (`check_saved_copies`) so the test suite proves
every watched phrase really is in the official source.
"""
import hashlib
import html as html_lib
import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger("source_checker")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST_PATH = os.path.join(ROOT, "data", "manifests", "sources_manifest.json")
BASELINE_REPORT_PATH = os.path.join(ROOT, "data", "manifests", "source_check_report.json")
USER_AGENT = "Mozilla/5.0 (compatible; GramUdyamSaathi-source-check/1.0; checks public scheme pages weekly)"
TIMEOUT_SECONDS = 45

RESULT_UNCHANGED = "UNCHANGED"
RESULT_CHANGED_OK = "CHANGED_KEY_FACTS_PRESENT"
RESULT_FACTS_MISSING = "KEY_FACTS_MISSING"
RESULT_FETCH_FAILED = "FETCH_FAILED"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_manifest() -> Dict[str, Any]:
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def sources_by_id() -> Dict[str, Dict[str, Any]]:
    return {s["source_id"]: s for s in load_manifest()["sources"]}


# ---------- text extraction and matching ----------
def html_to_text(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="ignore")
    text = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", text)
    text = re.sub(r"(?s)<!--.*?-->", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return html_lib.unescape(text)


def pdf_to_text(raw: bytes) -> str:
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(raw))
    return " ".join((page.extract_text() or "") for page in reader.pages)


def normalise(text: str) -> str:
    """Lower-case, one space between words, so a phrase matches regardless of line breaks and markup."""
    return re.sub(r"\s+", " ", text.replace(" ", " ")).strip().lower()


def extract_text(raw: bytes, is_pdf: bool) -> str:
    return normalise(pdf_to_text(raw) if is_pdf else html_to_text(raw))


def _is_pdf(source: Dict[str, Any], raw: Optional[bytes] = None) -> bool:
    if raw is not None and raw[:5] == b"%PDF-":
        return True
    return str(source.get("local_path", "")).lower().endswith(".pdf")


_DATE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b")
_LONG_NUMBER = re.compile(r"\b\d{1,3}(?:,\d{2,3}){2,}\b|\b\d{6,}\b")


def fingerprint(text: str) -> str:
    """Hash of the page text without dates and visitor counters, so a weekly counter tick is not a 'change'."""
    return hashlib.sha256(_LONG_NUMBER.sub("#", _DATE.sub("#", text)).encode("utf-8")).hexdigest()


def missing_phrases(text: str, phrases: List[str]) -> List[str]:
    return [p for p in phrases if normalise(p) not in text]


def saved_copy_bytes(source: Dict[str, Any]) -> bytes:
    with open(os.path.join(ROOT, source["local_path"]), "rb") as f:
        return f.read()


def check_saved_copies() -> Dict[str, List[str]]:
    """Offline: every watched phrase must be present in the saved official copy. Returns {source_id: missing}."""
    problems: Dict[str, List[str]] = {}
    for sid, src in sources_by_id().items():
        phrases = src.get("watch_phrases") or []
        if not phrases:
            continue
        raw = saved_copy_bytes(src)
        missing = missing_phrases(extract_text(raw, _is_pdf(src, raw)), phrases)
        if missing:
            problems[sid] = missing
    return problems


# ---------- live check ----------
def fetch(url: str) -> Dict[str, Any]:
    import requests
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS)
        return {"ok": resp.status_code == 200 and bool(resp.content), "status": resp.status_code, "content": resp.content,
                "error": None if resp.status_code == 200 else f"HTTP {resp.status_code}"}
    except Exception as e:  # network error, TLS failure, timeout
        return {"ok": False, "status": None, "content": b"", "error": f"{type(e).__name__}: {str(e)[:200]}"}


def check_source(source: Dict[str, Any], previous: Optional[Dict[str, Any]] = None,
                 fetcher=fetch) -> Dict[str, Any]:
    previous = previous or {}
    checked_at = now_iso()
    url = source.get("source_url")
    got = fetcher(url)
    entry: Dict[str, Any] = {
        "source_id": source["source_id"],
        "url": url,
        "checked_at": checked_at,
        "http_status": got.get("status"),
        "last_ok_at": previous.get("last_ok_at"),
        "first_changed_at": previous.get("first_changed_at"),
    }
    if not got["ok"]:
        entry.update({"result": RESULT_FETCH_FAILED, "error": got["error"],
                      "previous_result": previous.get("result") if previous.get("result") != RESULT_FETCH_FAILED
                      else previous.get("previous_result")})
        return entry

    raw = got["content"]
    saved = saved_copy_bytes(source)
    raw_sha = hashlib.sha256(raw).hexdigest()
    pdf = _is_pdf(source, raw)
    live_text = extract_text(raw, pdf)
    saved_text = extract_text(saved, _is_pdf(source, saved))
    missing = missing_phrases(live_text, source.get("watch_phrases") or [])
    identical = raw_sha == hashlib.sha256(saved).hexdigest() or live_text == saved_text

    if missing:
        result = RESULT_FACTS_MISSING
    elif identical:
        result = RESULT_UNCHANGED
    else:
        result = RESULT_CHANGED_OK
    entry.update({
        "result": result,
        "error": None,
        "raw_sha256": raw_sha,
        "identical_to_saved_copy": identical,
        "text_sha256": hashlib.sha256(live_text.encode("utf-8")).hexdigest(),
        "fingerprint": fingerprint(live_text),
        "phrases_checked": len(source.get("watch_phrases") or []),
        "missing_phrases": missing,
    })
    if result != RESULT_FACTS_MISSING:
        entry["last_ok_at"] = checked_at
    if result != RESULT_UNCHANGED and not entry.get("first_changed_at"):
        entry["first_changed_at"] = checked_at
    if result == RESULT_UNCHANGED:
        entry["first_changed_at"] = None
    return entry


def report_path() -> str:
    from app.config import settings
    return settings.SOURCE_CHECK_REPORT_PATH or BASELINE_REPORT_PATH


def load_report(path: Optional[str] = None) -> Dict[str, Any]:
    """The latest report: the runtime one if it exists, else the baseline committed with the code."""
    for candidate in ([path] if path else [report_path(), BASELINE_REPORT_PATH]):
        if candidate and os.path.exists(candidate):
            try:
                with open(candidate, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError) as e:
                logger.warning(f"Could not read source check report {candidate}: {e}")
    return {"checked_at": None, "results": {}}


def save_report(report: Dict[str, Any], path: Optional[str] = None) -> str:
    target = path or report_path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, target)
    return target


def run_check(previous: Optional[Dict[str, Any]] = None, fetcher=fetch,
              only: Optional[List[str]] = None) -> Dict[str, Any]:
    """Check every live-checkable source. Returns the new report (not yet saved)."""
    previous = previous if previous is not None else load_report()
    prev_results = previous.get("results", {})
    results: Dict[str, Any] = dict(prev_results)
    for sid, src in sources_by_id().items():
        if only and sid not in only:
            continue
        if not src.get("live_check") or not src.get("source_url"):
            continue
        results[sid] = check_source(src, prev_results.get(sid), fetcher=fetcher)
        logger.info(f"Source check {sid}: {results[sid]['result']}")
    return {"checked_at": now_iso(), "results": results}


def changes_needing_attention(old: Dict[str, Any], new: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    What the maintainer should hear about, without repeating last week's news:
    - a watched figure went missing (always, until it is fixed);
    - the page's wording changed since the previous check (dates and counters ignored);
    - the site became unreachable (once, when it first fails).
    """
    out = []
    for sid, entry in new.get("results", {}).items():
        before = old.get("results", {}).get(sid, {})
        result = entry.get("result")
        if result == RESULT_FACTS_MISSING:
            out.append(entry)
        elif result == RESULT_FETCH_FAILED:
            if before.get("result") != RESULT_FETCH_FAILED:
                out.append(entry)
        elif result == RESULT_CHANGED_OK and before.get("fingerprint") and before.get("fingerprint") != entry.get("fingerprint"):
            out.append(entry)
    return out


# ---------- archive.org ----------
def wayback_lookup(url: str) -> Optional[str]:
    """Closest existing Wayback Machine snapshot of the URL, or None."""
    import requests
    try:
        r = requests.get("https://archive.org/wayback/available", params={"url": url},
                         headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS)
        snap = (r.json().get("archived_snapshots") or {}).get("closest") or {}
        if snap.get("available") and snap.get("url"):
            return snap["url"].replace("http://web.archive.org", "https://web.archive.org")
    except Exception as e:
        logger.warning(f"Wayback lookup failed for {url}: {e}")
    return None


def wayback_save(url: str) -> Optional[str]:
    """Ask the Wayback Machine to capture the URL now. Returns the snapshot URL if it reports one."""
    import requests
    try:
        r = requests.get(f"https://web.archive.org/save/{url}", headers={"User-Agent": USER_AGENT},
                         timeout=120, allow_redirects=True)
        if r.status_code == 200 and "/web/" in r.url:
            return r.url
        loc = r.headers.get("Content-Location")
        if loc:
            return "https://web.archive.org" + loc
    except Exception as e:
        logger.warning(f"Wayback save failed for {url}: {e}")
    return None
