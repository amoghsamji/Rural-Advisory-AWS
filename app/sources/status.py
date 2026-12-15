"""
Per-scheme freshness status, shown next to every figure the bot, the DPR and the website give.

Inputs: the `verification` block of each rule file (valid_until, review interval, last manual verification)
and the latest source check report (did the live official page still carry the watched figures?).

- SOURCE_CHANGED: a watched figure is missing from the live official page. The scheme's figures are
  withheld until a person re-verifies the rules.
- EXPIRED: the source says the terms ran out (valid_until has passed) and no renewal has been verified.
  Figures are shown, clearly flagged, because they are the last official terms.
- REVIEW_DUE: nobody and nothing has confirmed the terms for longer than the review interval.
- CURRENT: confirmed within the review interval.
"""
import json
import os
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any, Dict, List, Optional

from app.sources import checker

SCHEMES_DIR = os.path.join(checker.ROOT, "data", "processed", "schemes")

SCHEME_FILES = {
    "NSFDC": "nsfdc_rules.json",
    "NBCFDC": "nbcfdc_rules.json",
    "NSTFDC": "nstfdc_rules.json",
    "PMEGP": "pmegp_rules.json",
    "MUDRA": "pmmy_pib_2024_rules.json",
}
SCHEME_LABELS = {
    "NSFDC": "NSFDC loans (Scheduled Castes)",
    "NBCFDC": "NBCFDC loans (Backward Classes)",
    "NSTFDC": "NSTFDC loans (Scheduled Tribes)",
    "PMEGP": "PMEGP subsidy",
    "MUDRA": "MUDRA loans",
}

CURRENT = "CURRENT"
REVIEW_DUE = "REVIEW_DUE"
EXPIRED = "EXPIRED"
SOURCE_CHANGED = "SOURCE_CHANGED"


def today() -> date:
    """Separate function so tests can fix the date."""
    return date.today()


def _date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).date() if "T" in value else date.fromisoformat(value[:10])
    except ValueError:
        return None


@lru_cache(maxsize=None)
def verification(scheme: str) -> Dict[str, Any]:
    with open(os.path.join(SCHEMES_DIR, SCHEME_FILES[scheme]), "r", encoding="utf-8") as f:
        return json.load(f).get("verification") or {}


def scheme_status(scheme: str, on: Optional[date] = None, report: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    on = on or today()
    report = report if report is not None else checker.load_report()
    results = report.get("results", {})
    manifest = checker.sources_by_id()
    v = verification(scheme)

    sources: List[Dict[str, Any]] = []
    live_ok_dates: List[Optional[date]] = []
    changed: List[Dict[str, Any]] = []
    for sid in v.get("source_ids", []):
        src = manifest.get(sid, {})
        res = results.get(sid) or {}
        entry = {
            "source_id": sid,
            "title": src.get("title"),
            "organization": src.get("organization"),
            "url": src.get("source_url"),
            "url_type": src.get("url_type"),
            "archive_url": src.get("archive_url"),
            "live_result": res.get("result"),
            "last_live_check": res.get("checked_at"),
            "last_ok_at": res.get("last_ok_at"),
        }
        sources.append(entry)
        if src.get("live_check"):
            live_ok_dates.append(_date(res.get("last_ok_at")))
        if res.get("result") == checker.RESULT_FACTS_MISSING:
            changed.append({**entry, "missing_phrases": res.get("missing_phrases", []),
                            "changed_on": res.get("first_changed_at") or res.get("checked_at")})

    # Terms count as verified on the later of: the last recorded manual verification, and the date the
    # live check last confirmed every one of the scheme's live-checked pages.
    last_verified = _date(v.get("last_verified_on"))
    if live_ok_dates and all(live_ok_dates):
        live_confirmed = min(live_ok_dates)
        last_verified = max(d for d in (last_verified, live_confirmed) if d)
    review_days = int(v.get("review_every_days") or 90)
    review_by = last_verified + timedelta(days=review_days) if last_verified else None
    valid_until = _date(v.get("valid_until"))

    if changed:
        status = SOURCE_CHANGED
    elif valid_until and on > valid_until:
        status = EXPIRED
    elif review_by is None or on > review_by:
        status = REVIEW_DUE
    else:
        status = CURRENT

    return {
        "scheme": scheme,
        "label": SCHEME_LABELS[scheme],
        "status": status,
        "show_figures": status != SOURCE_CHANGED,
        "last_verified_on": last_verified.isoformat() if last_verified else None,
        "review_by": review_by.isoformat() if review_by else None,
        "valid_until": valid_until.isoformat() if valid_until else None,
        "validity_note": v.get("validity_note"),
        "source_dated": v.get("source_dated"),
        "source_dated_note": v.get("source_dated_note"),
        "verification_log": v.get("verification_log", []),
        "sources": sources,
        "changed_sources": changed,
    }


def all_statuses(on: Optional[date] = None, report: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    report = report if report is not None else checker.load_report()
    return [scheme_status(s, on=on, report=report) for s in SCHEME_FILES]


def display_date(iso: Optional[str]) -> str:
    """DD-MM-YYYY, the form Indian offices use, readable in every language the bot speaks."""
    d = _date(iso)
    return d.strftime("%d-%m-%Y") if d else "—"
