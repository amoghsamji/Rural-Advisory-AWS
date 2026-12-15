"""
Fills the {{...}} placeholders of templates/landing.html.

Every scheme figure on the public page is rendered here from the same rule files and finance engine the bot
uses, and every scheme carries its freshness status from app.sources.status. Nothing on the page is typed by
hand, so the website cannot drift from what the bot says.
"""
import json
import os
from functools import lru_cache
from html import escape
from typing import Any, Dict, List

from app.finance.formatting import format_inr
from app.finance.multi_schemes import get_all_eligible_schemes
from app.sources import checker
from app.sources.status import (CURRENT, EXPIRED, REVIEW_DUE, SCHEME_FILES, SCHEME_LABELS, SOURCE_CHANGED,
                                all_statuses, display_date)

ROOT = checker.ROOT
SCHEMES_DIR = os.path.join(ROOT, "data", "processed", "schemes")

# The worked example on the page: one coherent applicant, run through the real engine.
EXAMPLE_PROFILE = {"social_category": "obc", "gender": "female", "area_type": "rural", "age": 32,
                   "annual_family_income": 180000, "special_status": None}
EXAMPLE_TRADE = "dairy"
EXAMPLE_DISTRICT = "Belagavi"
EXAMPLE_BENCHMARK_ID = "NABARD_KA_DAIRY_2COW_HF_2026_27"

STATUS_TEXT = {
    CURRENT: ("Current", "ok"),
    REVIEW_DUE: ("Review due", "wait"),
    EXPIRED: ("Validity ended", "bad"),
    SOURCE_CHANGED: ("Source changed: figures withheld", "bad"),
}


def _rules(filename: str) -> Dict[str, Dict[str, Any]]:
    with open(os.path.join(SCHEMES_DIR, filename), encoding="utf-8") as f:
        return {r["rule_id"]: r for r in json.load(f)["rules"]}


def _num(value: float) -> str:
    return f"{value:g}"


def corporation_rate_range() -> str:
    """Lowest and highest beneficiary interest rate across NSFDC, NBCFDC and NSTFDC (all schemes, all slabs)."""
    rates: List[float] = []
    for code in ("NSFDC", "NBCFDC", "NSTFDC"):
        for rule in _rules(SCHEME_FILES[code]).values():
            if rule.get("unit") == "PERCENT_PA" and "INTEREST" in rule["parameter"]:
                rates.append(float(rule["value"]))
            elif rule["parameter"] == "BENEFICIARY_INTEREST_SLABS":
                rates += [float(s["pct"]) for s in rule["value"]]
    return f"{_num(min(rates))}–{_num(max(rates))}"


def pmegp_subsidy_range() -> str:
    pcts = [float(r["value"]) for r in _rules(SCHEME_FILES["PMEGP"]).values() if r["parameter"] == "SUBSIDY_PCT"]
    return f"{_num(min(pcts))}–{_num(max(pcts))}"


def pmegp_top_subsidy() -> str:
    return _num(float(_rules(SCHEME_FILES["PMEGP"])["PMEGP_MARGIN_MONEY_SUBSIDY_RURAL_SPECIAL"]["value"]))


def mudra_max_lakh() -> str:
    return _num(float(_rules(SCHEME_FILES["MUDRA"])["PMMY_TARUN_PLUS"]["value"]) / 100000)


def informal_20_plus() -> str:
    """Share of rural Karnataka's non-institutional debt at 20% a year or more (AIDIS 2019, Statement 10)."""
    with open(os.path.join(ROOT, "data", "processed", "aidis", "credit_statistics.json"), encoding="utf-8") as f:
        stats = json.load(f)["statistics"]
    total = sum(s["value"] for s in stats if s["indicator"] == "NON_INSTITUTIONAL_DEBT_ROI_SHARE_PCT"
                and not s["interest_rate_bracket"].startswith("NIL"))
    return _num(round(total, 1))


@lru_cache(maxsize=1)
def _benchmark() -> Dict[str, Any]:
    with open(os.path.join(ROOT, "data", "processed", "nabard", "karnataka_benchmarks.json"), encoding="utf-8") as f:
        return next(b for b in json.load(f)["benchmarks"] if b["benchmark_id"] == EXAMPLE_BENCHMARK_ID)


def _example_values(statuses: Dict[str, Dict[str, Any]]) -> Dict[str, str]:
    bench = _benchmark()
    cost = float(bench["total_cost"])
    capital = sum(i["amount"] for i in bench["cost_breakdown"] if i["category"] in ("LIVESTOCK", "CIVIL_STRUCTURE"))
    running = sum(i["amount"] for i in bench["cost_breakdown"] if i["category"].startswith("RECURRING"))
    schemes = get_all_eligible_schemes(cost, trade=EXAMPLE_TRADE, district=EXAMPLE_DISTRICT, profile=EXAMPLE_PROFILE)
    corp, pmegp, mudra = schemes["primary_sca"], schemes["pmegp"], schemes["mudra"]

    def money(value: Any) -> str:
        return format_inr(value) if isinstance(value, (int, float)) else "withheld"

    def months_to_years(months: Any) -> str:
        return f"{_num(months / 12)} yrs" if isinstance(months, (int, float)) else "withheld"

    return {
        "EX_COST": format_inr(cost),
        "EX_COST_LAKH": _num(cost / 100000),
        "EX_BENCH_CAPITAL": format_inr(capital),
        "EX_BENCH_RUNNING": format_inr(running),
        "EX_BENCH_PAGE": str(bench["source_page"]),
        "EX_CORP_NAME": escape(corp.get("scheme_name") or "Corporation loan"),
        "EX_CORP_LOAN": money(corp.get("loan")),
        "EX_CORP_LOAN_PCT": _num(corp["loan_pct"]) if corp.get("loan_pct") else "",
        "EX_CORP_OWN_PCT": _num(corp["margin_pct"]) if corp.get("margin_pct") else "",
        "EX_CORP_MARGIN": money(corp.get("margin")),
        "EX_CORP_RATE": f"{_num(corp['rate'])}%" if corp.get("rate") else "withheld",
        "EX_CORP_TENURE": months_to_years(corp.get("tenure")),
        "EX_CORP_MORAT": f"{corp['morat']} mo" if corp.get("morat") else "",
        "EX_CORP_INSTALMENT": money(corp.get("quarterly_instalment")),
        "EX_CORP_INCOME_LIMIT": money(corp.get("income_limit")),
        "EX_CORP_STATUS": escape(_status_short(corp.get("source_status"))),
        "EX_PMEGP_SUBSIDY": money(pmegp.get("subsidy_amount")),
        "EX_PMEGP_PCT": f"{_num(pmegp['subsidy_pct'])}%" if pmegp.get("subsidy_pct") else "withheld",
        "EX_PMEGP_LOAN": money(pmegp.get("bank_loan")),
        "EX_PMEGP_OWN": money(pmegp.get("own_contribution")),
        "EX_MUDRA_TIER": escape(mudra.get("tier") or "withheld"),
        "EX_MUDRA_STATUS": escape(_status_short(mudra.get("source_status"))),
        "PMEGP_NOTE": escape(_pmegp_note(statuses.get("PMEGP"))),
    }


def _status_short(status: Dict[str, Any] = None) -> str:
    if not status:
        return ""
    label = STATUS_TEXT.get(status["status"], (status["status"], ""))[0]
    return f"{label} · checked {display_date(status.get('last_verified_on'))}"


def _pmegp_note(status: Dict[str, Any] = None) -> str:
    if not status:
        return ""
    if status["status"] == EXPIRED:
        return (f"PMEGP's approved period ended on {display_date(status.get('valid_until'))}. When we last checked "
                f"({display_date(status.get('last_verified_on'))}) no official continuation had been published. "
                "Saathi still shows these last official terms, clearly flagged; ask the DIC or KVIC office "
                "whether applications are open.")
    if status["status"] == SOURCE_CHANGED:
        return "PMEGP's official guideline changed; its figures are withheld until re-verified."
    return f"Terms checked against the official guidelines on {display_date(status.get('last_verified_on'))}."


LIVE_TEXT = {
    checker.RESULT_UNCHANGED: "live check: unchanged",
    checker.RESULT_CHANGED_OK: "live check: page updated, key figures still present",
    checker.RESULT_FACTS_MISSING: "live check: key figures missing",
    checker.RESULT_FETCH_FAILED: "live check: could not reach the page",
}


def _source_dated(st: Dict[str, Any]) -> str:
    if st.get("source_dated"):
        return display_date(st["source_dated"])
    return st.get("source_dated_note") or "undated page"


def _link(url: str, text: str) -> str:
    if not url:
        return escape(text)
    return f'<a href="{escape(url)}" target="_blank" rel="noopener">{escape(text)}</a>'


def sources_rows(statuses: Dict[str, Dict[str, Any]]) -> str:
    """One card per scheme: status, dates, official links, archived copies and the verification log."""
    cards = []
    for code in SCHEME_FILES:
        st = statuses.get(code)
        if not st:
            continue
        label, tone = STATUS_TEXT.get(st["status"], (st["status"], ""))
        links = []
        for src in st.get("sources", []):
            title = src.get("title") or src.get("source_id")
            archive = (f' · {_link(src["archive_url"], "archived copy")}' if src.get("archive_url") else "")
            live = LIVE_TEXT.get(src.get("live_result"), "")
            live = f' <small>({escape(live)})</small>' if live else ""
            links.append(f"<li>{_link(src.get('url'), title)}{archive}{live}</li>")
        log = "".join(
            f"<li><span>{escape(display_date(e.get('date')))}</span> {escape(e.get('by', ''))}: {escape(e.get('what', ''))}</li>"
            for e in st.get("verification_log", []))
        valid = (f"<div><span>Valid until</span><b>{escape(display_date(st['valid_until']))}</b></div>"
                 if st.get("valid_until") else "")
        note = f'<p class="src-note">{escape(st["validity_note"])}</p>' if st.get("validity_note") else ""
        cards.append(
            f'<div class="src-card reveal">'
            f'<div class="src-head"><h3>{escape(SCHEME_LABELS.get(code, code))}</h3>'
            f'<span class="pill {tone}">{escape(label)}</span></div>'
            f'<div class="src-kv">'
            f'<div><span>Source dated</span><b>{escape(_source_dated(st))}</b></div>'
            f'<div><span>Last verified</span><b>{escape(display_date(st.get("last_verified_on")))}</b></div>'
            f'<div><span>Next review by</span><b>{escape(display_date(st.get("review_by")))}</b></div>'
            f'{valid}</div>{note}'
            f'<ul class="src-links">{"".join(links)}</ul>'
            f'<details><summary>Who verified it, and when</summary><ul class="src-log">{log}</ul></details>'
            f'</div>')
    return "\n".join(cards)


def fill_landing(html: str) -> str:
    report = checker.load_report()
    statuses = {s["scheme"]: s for s in all_statuses(report=report)}
    values = {
        "CORP_RATE_RANGE": corporation_rate_range(),
        "PMEGP_SUBSIDY_RANGE": pmegp_subsidy_range(),
        "PMEGP_TOP_SUBSIDY": pmegp_top_subsidy(),
        "MUDRA_MAX_LAKH": mudra_max_lakh(),
        "AIDIS_INFORMAL_20_PLUS": informal_20_plus(),
        "SOURCE_CARDS": sources_rows(statuses),
        "SOURCE_CHECKED_AT": escape(display_date(report["checked_at"][:10]) if report.get("checked_at") else "not yet run"),
    }
    values.update(_example_values(statuses))
    for key, value in values.items():
        html = html.replace("{{" + key + "}}", value)
    return html
