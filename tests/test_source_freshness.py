"""
Source verification and freshness:
- every watched phrase is in the saved official copy, and every scheme rule file has a verification record;
- the live check classifies pages correctly (unchanged / changed / key figures missing / unreachable);
- scheme status: CURRENT, REVIEW_DUE, EXPIRED (PMEGP), SOURCE_CHANGED (figures withheld);
- alerts reach the maintainer once per change, and withheld figures never reach the applicant;
- the website shows only engine-rendered figures and the sources section.
"""
import copy
import re
from datetime import date
from unittest.mock import patch

import pytest

from app.sources import checker, scheduler
from app.sources import status as st
from app.retrieval.models import RetrievedEvidence

TODAY = date(2026, 12, 15)


def _ok(content: bytes):
    return {"ok": True, "status": 200, "content": content, "error": None}


def _fetcher_from_saved(mutate=None):
    by_url = {s["source_url"]: s for s in checker.sources_by_id().values() if s.get("source_url")}

    def fetch(url):
        src = by_url[url]
        raw = checker.saved_copy_bytes(src)
        return _ok(mutate(src, raw) if mutate else raw)
    return fetch


def _report_with(results_override):
    base = copy.deepcopy(checker.load_report(checker.BASELINE_REPORT_PATH))
    for sid, override in results_override.items():
        base["results"].setdefault(sid, {}).update(override)
    return base


# ---------- records ----------
def test_saved_copies_contain_every_watched_phrase():
    assert checker.check_saved_copies() == {}


def test_every_scheme_has_a_complete_verification_record():
    manifest = checker.sources_by_id()
    for scheme in st.SCHEME_FILES:
        v = st.verification(scheme)
        for key in ("source_ids", "last_verified_on", "review_every_days", "verification_log"):
            assert v.get(key), (scheme, key)
        assert all(sid in manifest for sid in v["source_ids"]), scheme
        assert all(e.get("date") and e.get("by") and e.get("what") for e in v["verification_log"]), scheme


def test_exact_official_documents_have_archived_copies():
    for sid, src in checker.sources_by_id().items():
        if src.get("url_type") == "EXACT_DOCUMENT":
            assert src.get("archive_url", "").startswith("https://web.archive.org/"), sid


def test_non_government_source_is_labelled_and_never_official():
    src = checker.sources_by_id()["SAMADHAN_FLOUR_MILL_PROJECT_PROFILE"]
    assert src["verification_status"] == "NON_GOVERNMENT_REFERENCE"
    assert "not a government" in src["organization"]


# ---------- live check ----------
def test_unchanged_pages_are_reported_unchanged():
    report = checker.run_check(previous={"results": {}}, fetcher=_fetcher_from_saved())
    live = {sid: r for sid, r in report["results"].items()}
    assert live and all(r["result"] == checker.RESULT_UNCHANGED for r in live.values())
    assert all(r["last_ok_at"] for r in live.values())


def test_missing_watched_figure_is_detected():
    target = "NBCFDC_PATTERN_OF_FINANCE_2025"
    phrase = checker.sources_by_id()[target]["watch_phrases"][0]

    def drop_phrase(src, raw):
        if src["source_id"] != target:
            return raw
        text = checker.html_to_text(raw)
        return re.sub(re.escape(phrase), "", text, flags=re.IGNORECASE).encode("utf-8")

    report = checker.run_check(previous={"results": {}}, fetcher=_fetcher_from_saved(drop_phrase), only=[target])
    entry = report["results"][target]
    assert entry["result"] == checker.RESULT_FACTS_MISSING
    assert phrase in entry["missing_phrases"]
    assert entry["last_ok_at"] is None


def test_unreachable_page_is_reported_and_keeps_last_ok_date():
    previous = {"results": {"PIB_PMMY_LIMIT_20_LAKH_2024": {"result": "UNCHANGED", "last_ok_at": "2026-12-01T00:00:00+05:30"}}}
    report = checker.run_check(previous=previous, only=["PIB_PMMY_LIMIT_20_LAKH_2024"],
                               fetcher=lambda url: {"ok": False, "status": None, "content": b"", "error": "Timeout"})
    entry = report["results"]["PIB_PMMY_LIMIT_20_LAKH_2024"]
    assert entry["result"] == checker.RESULT_FETCH_FAILED
    assert entry["last_ok_at"] == "2026-12-01T00:00:00+05:30"


def test_fingerprint_ignores_dates_and_visitor_counters():
    a = "loan up to rs 25 lakh. last updated 23.09.2026. visitors 1,23,45,678"
    b = "loan up to rs 25 lakh. last updated 15.12.2026. visitors 1,23,99,001"
    assert checker.fingerprint(a) == checker.fingerprint(b)
    assert checker.fingerprint(a) != checker.fingerprint(a.replace("25 lakh", "30 lakh"))


# ---------- alerts ----------
def test_alerts_are_sent_once_per_change():
    def r(sid, result, fp=None):
        return {"source_id": sid, "result": result, "fingerprint": fp}
    old = {"results": {"A": r("A", "CHANGED_KEY_FACTS_PRESENT", "x"), "B": r("B", "FETCH_FAILED"),
                       "C": r("C", "KEY_FACTS_MISSING")}}
    new = {"results": {"A": r("A", "CHANGED_KEY_FACTS_PRESENT", "x"), "B": r("B", "FETCH_FAILED"),
                       "C": r("C", "KEY_FACTS_MISSING"), "D": r("D", "CHANGED_KEY_FACTS_PRESENT", "y")}}

    def alerted():
        return {c["source_id"] for c in checker.changes_needing_attention(old, new)}

    # Missing figures repeat until fixed; a repeated failure and a first-seen page are not news
    assert alerted() == {"C"}
    new["results"]["A"]["fingerprint"] = "z"           # wording changed since last week
    new["results"]["E"] = r("E", "FETCH_FAILED")       # newly unreachable
    assert alerted() == {"A", "C", "E"}


def test_scheduler_alerts_maintainer_when_a_figure_disappears(tmp_path):
    new = {"checked_at": "2026-12-22T09:00:00+05:30", "results": {"NSFDC_SCHEME_PAGE_2026": {
        "source_id": "NSFDC_SCHEME_PAGE_2026", "result": "KEY_FACTS_MISSING", "missing_phrases": ["6.5%"],
        "url": "https://nsfdc.nic.in/scheme"}}}
    with patch.object(checker, "load_report", return_value={"results": {}}), \
         patch.object(checker, "run_check", return_value=new), \
         patch.object(checker, "save_report", return_value=str(tmp_path / "r.json")), \
         patch.object(scheduler, "send_alert") as alert:
        scheduler.run_once()
    text = alert.call_args[0][0]
    assert "NSFDC_SCHEME_PAGE_2026" in text and "MISSING" in text and "withholds" in text


# ---------- status ----------
def test_pmegp_is_expired():
    s = st.scheme_status("PMEGP", on=TODAY)
    assert s["status"] == st.EXPIRED
    assert s["valid_until"] == "2026-03-31"
    assert s["show_figures"] is True  # last official terms are shown, clearly flagged


@pytest.mark.parametrize("scheme", ["NSFDC", "NBCFDC", "NSTFDC", "MUDRA"])
def test_verified_schemes_are_current_then_fall_due_for_review(scheme):
    assert st.scheme_status(scheme, on=TODAY)["status"] == st.CURRENT
    assert st.scheme_status(scheme, on=date(2027, 6, 1))["status"] == st.REVIEW_DUE


def test_changed_source_withholds_figures():
    report = _report_with({"NBCFDC_PATTERN_OF_FINANCE_2025": {
        "result": "KEY_FACTS_MISSING", "missing_phrases": ["8%"], "first_changed_at": "2026-12-20T09:00:00+05:30"}})
    s = st.scheme_status("NBCFDC", on=TODAY, report=report)
    assert s["status"] == st.SOURCE_CHANGED
    assert s["show_figures"] is False
    assert s["changed_sources"][0]["source_id"] == "NBCFDC_PATTERN_OF_FINANCE_2025"


def _changed_status(scheme):
    sid = st.verification(scheme)["source_ids"][0]
    report = _report_with({sid: {"result": "KEY_FACTS_MISSING", "missing_phrases": ["x"],
                                 "first_changed_at": "2026-12-20T09:00:00+05:30"}})
    real = st.scheme_status
    return lambda key, **kw: real(key, on=TODAY, report=report) if key == scheme else real(key, on=TODAY)


def test_withheld_corporation_loan_shows_no_figures():
    from app.finance.multi_schemes import get_all_eligible_schemes
    from app.ai.advisory_text import corporation_block
    with patch("app.finance.multi_schemes.scheme_status", _changed_status("NBCFDC")):
        res = get_all_eligible_schemes(229000.0, trade="dairy", profile={"social_category": "obc", "annual_family_income": 1e5})
    corp = res["primary_sca"]
    assert corp["available"] is False and corp["reason_code"] == "source_changed"
    assert corp["loan"] is None and corp["rate"] is None
    text = corporation_block(corp, "english", "Belagavi", 100000)
    assert "1,94,650" not in text and "8%" not in text


def test_withheld_pmegp_shows_no_subsidy():
    from app.finance.multi_schemes import get_all_eligible_schemes
    from app.ai.pmegp_text import format_pmegp_block
    with patch("app.finance.multi_schemes.scheme_status", _changed_status("PMEGP")):
        res = get_all_eligible_schemes(229000.0, trade="dairy", profile={
            "social_category": "obc", "gender": "female", "area_type": "rural", "annual_family_income": 1e5})
    pmegp = res["pmegp"]
    assert pmegp["withheld"] is True and pmegp["subsidy_amount"] is None
    assert "80,150" not in format_pmegp_block(pmegp, "english")


def test_expired_pmegp_is_flagged_in_the_answer():
    from app.finance.multi_schemes import get_all_eligible_schemes
    from app.ai.pmegp_text import format_pmegp_block
    res = get_all_eligible_schemes(229000.0, trade="dairy", profile={
        "social_category": "obc", "gender": "female", "area_type": "rural", "annual_family_income": 1e5})
    text = format_pmegp_block(res["pmegp"], "english")
    assert "31-03-2026" in text and "80,150" in text


# ---------- factual answers ----------
def _pmegp_evidence():
    return [RetrievedEvidence(chunk_id="PMEGP_X", text="PMEGP rural special category subsidy 35%.",
                              source_id="PMEGP_REVISED_GUIDELINES_2023", source_title="PMEGP guidelines",
                              source_organization="Ministry of MSME", source_page=4, source_type="GOVERNMENT_SCHEME_RULE",
                              verification_status="VERIFIED_OFFICIAL", relevance_score=0.9, document_hash="h",
                              metadata={"scheme": "PMEGP"})]


def test_factual_answer_about_pmegp_carries_the_expiry_warning():
    from app.retrieval.router import execute_authoritative_routing
    with patch("app.retrieval.router.retrieve_evidence", return_value=_pmegp_evidence()), \
         patch("app.ai.llm_client.call_llm_chat", return_value="PMEGP gives 35% to rural special category applicants."):
        res = execute_authoritative_routing("What subsidy does PMEGP give?", language="english")
    assert "31-03-2026" in res["answer"]


def test_factual_answer_drops_passages_of_a_changed_source():
    from app.retrieval.router import execute_authoritative_routing
    with patch("app.retrieval.router.retrieve_evidence", return_value=_pmegp_evidence()), \
         patch("app.sources.status.scheme_status", _changed_status("PMEGP")), \
         patch("app.ai.llm_client.call_llm_chat", return_value="PMEGP gives 35%.") as llm:
        res = execute_authoritative_routing("What subsidy does PMEGP give?", language="english")
    assert res["evidence"] == []
    assert "35%" not in res["answer"]
    assert "withheld" in res["answer"]
    llm.assert_not_called()


# ---------- website ----------
def test_landing_page_is_rendered_from_the_engine():
    from fastapi.testclient import TestClient
    from app.main import app
    html = TestClient(app).get("/").text
    assert not re.search(r"\{\{(?!TELEGRAM_LINK|CTA_CLASS)[A-Z_]+\}\}", html)
    for stale in ("36–60%", "6.5–8", "SCA Term Loan Scheme", "₹26,500", "₹2,06,100"):
        assert stale not in html, stale
    for fresh in ("₹1,94,650", "₹80,150", "58.8", "4–10", "Validity ended", 'id="sources"', "archived copy"):
        assert fresh in html, fresh


def test_sources_status_endpoint():
    from fastapi.testclient import TestClient
    from app.main import app
    body = TestClient(app).get("/api/sources/status").json()
    by_scheme = {s["scheme"]: s for s in body["schemes"]}
    assert set(by_scheme) == set(st.SCHEME_FILES)
    assert by_scheme["PMEGP"]["status"] in (st.EXPIRED, st.SOURCE_CHANGED)
    assert all(s["sources"] and s["verification_log"] for s in body["schemes"])
