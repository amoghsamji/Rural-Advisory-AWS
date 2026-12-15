"""
Runs every applicant combination through the finance engine, compares each result with the independent
oracle (tests/scheme_oracle.py, written from the official terms) and writes:
  docs/SCHEME_MATRIX_REPORT.md   readable tables and the mismatch count
  docs/scheme_matrix_corporation.csv   every corporation-loan combination with its output

Usage:  python scripts/scheme_matrix_report.py
Exit code 1 if any combination disagrees with the oracle.
"""
import csv
import itertools
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.finance.corporation_loans import compute_corporation_loan  # noqa: E402
from app.finance.formatting import format_inr  # noqa: E402
from app.finance.multi_schemes import compute_mudra  # noqa: E402
from app.finance.pmegp import compute_pmegp  # noqa: E402
from app.sources.status import all_statuses, display_date  # noqa: E402
from tests import scheme_oracle as oracle  # noqa: E402
from tests.test_scheme_matrix import (AGES, AREAS, CATEGORIES, COSTS, EDUCATION, GENDERS,  # noqa: E402
                                      INCOMES, SPECIAL)

LAKH = 100000.0
CAT_LABEL = {"general": "General", "sc": "SC", "st": "ST", "obc": "OBC", "minority": "Minority", None: "(not stated)"}


def _close(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 0.01)


def money(v):
    return format_inr(v) if isinstance(v, (int, float)) else "—"


def corp_cell(r):
    if not r["available"]:
        return f"none ({r['reason_code']})"
    return f"{r['scheme']}: {money(r['loan'])} at {r['rate']:g}%, {r['repayment_quarters']} qtrs of {money(r['quarterly_instalment'])}"


def run():
    sys.stdout.reconfigure(encoding="utf-8")
    out_md = os.path.join(ROOT, "docs", "SCHEME_MATRIX_REPORT.md")
    out_csv = os.path.join(ROOT, "docs", "scheme_matrix_corporation.csv")

    # ---------- corporation ----------
    corp_rows, corp_bad = [], []
    for category, gender, income, cost in itertools.product(CATEGORIES, GENDERS, INCOMES, COSTS):
        got = compute_corporation_loan(cost, {"social_category": category, "gender": gender, "annual_family_income": income})
        exp = oracle.expected_corporation(cost, category, income, gender)
        ok = got["available"] == exp["available"] and got.get("agency") == exp.get("agency")
        if ok and exp["available"]:
            ok = got["scheme"] == exp["scheme"] and all(
                _close(got[k], exp[k]) for k in ("loan", "margin", "rate", "repayment_quarters", "quarterly_instalment"))
        elif ok:
            ok = got["reason_code"] == exp["reason_code"]
        if not ok:
            corp_bad.append((category, gender, income, cost))
        corp_rows.append({
            "category": category or "", "gender": gender or "", "annual_family_income": income or "",
            "project_cost": cost, "agency": got.get("agency") or "", "scheme": got.get("scheme") if got["available"] else "",
            "available": got["available"], "reason": got.get("reason_code") or "",
            "loan": got.get("loan") if got["available"] else "", "rate_pct": got.get("rate") if got["available"] else "",
            "repayment_quarters": got.get("repayment_quarters") if got["available"] else "",
            "quarterly_instalment": got.get("quarterly_instalment") if got["available"] else "",
            "matches_oracle": ok,
        })

    # ---------- PMEGP ----------
    pmegp_count, pmegp_bad = 0, []
    for category, gender, area, special, cost, trade, age, edu in itertools.product(
            CATEGORIES, GENDERS, AREAS, SPECIAL, COSTS, oracle.TRADES, AGES, EDUCATION):
        profile = {"social_category": category, "gender": gender, "area_type": area, "special_status": special,
                   "age": age, "education_8th_pass": edu}
        got = compute_pmegp(cost, trade, profile)
        exp = oracle.expected_pmegp(cost, trade, category, gender, area, special, age, edu)
        pmegp_count += 1
        ok = got["eligible"] == exp["eligible"]
        if ok and exp["eligible"] is False:
            ok = sorted(got["ineligible_codes"]) == sorted(exp["codes"])
        if ok and exp["eligible"]:
            ok = got["subsidy_pct"] == exp["subsidy_pct"] and all(
                _close(got[k], exp[k]) for k in ("subsidy_amount", "own_contribution", "bank_loan"))
        if ok and exp["eligible"] is None:
            ok = got["subsidy_amount"] is None
        if not ok:
            pmegp_bad.append((category, gender, area, special, cost, trade, age, edu))

    # ---------- MUDRA ----------
    mudra_bad = [c for c in COSTS if compute_mudra(c)["tier"] != oracle.expected_mudra(c)["tier"]
                 or compute_mudra(c)["max_loan"] != oracle.expected_mudra(c)["max_loan"]]

    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(corp_rows[0].keys()))
        w.writeheader()
        w.writerows(corp_rows)

    total = len(corp_rows) + pmegp_count + len(COSTS)
    bad = len(corp_bad) + len(pmegp_bad) + len(mudra_bad)
    L = []
    L += ["# Scheme matrix: every applicant combination checked against the official terms", "",
          f"Generated {date.today().strftime('%d-%m-%Y')} by `scripts/scheme_matrix_report.py`. "
          "Each combination is run through the finance engine and compared with an independent oracle "
          "(`tests/scheme_oracle.py`) whose values are typed from the official pages, not read from the rule files. "
          "The same matrix runs as `tests/test_scheme_matrix.py`.", "",
          "## Result", "",
          "| Scheme | Combinations | Disagree with oracle |", "|---|---:|---:|",
          f"| National corporation loans (category × gender × income × cost) | {len(corp_rows):,} | {len(corp_bad)} |",
          f"| PMEGP (category × gender × area × special status × cost × activity × age × education) | {pmegp_count:,} | {len(pmegp_bad)} |",
          f"| MUDRA (cost) | {len(COSTS)} | {len(mudra_bad)} |",
          f"| **Total** | **{total:,}** | **{bad}** |", "",
          "Axes: categories General, SC, ST, OBC, Minority and not stated; gender man, woman, transgender, not stated; "
          "family income ₹1 lakh, ₹4 lakh, ₹6 lakh, not stated; project costs "
          + ", ".join(money(c) for c in COSTS) + "; activities " + ", ".join(oracle.TRADES) + "; age 17, 18, not stated; "
          "8th pass yes, no, not stated.", ""]

    L += ["## 1. Which corporation each category is sent to", "",
          "Family income ₹1 lakh, project cost ₹2,29,000.", "",
          "| Category | Corporation | Result |", "|---|---|---|"]
    for cat in CATEGORIES:
        r = compute_corporation_loan(2.29 * LAKH, {"social_category": cat, "annual_family_income": LAKH, "gender": "male"})
        L.append(f"| {CAT_LABEL[cat]} | {r.get('agency') or '—'} | {corp_cell(r)} |")
    L += ["", "General-category applicants have no national finance corporation; minorities' NMDFC terms are not yet "
          "verified from an official source, so none are shown; with no category stated, no corporation is chosen.", ""]

    L += ["## 2. Corporation loan by project cost", "", "Family income ₹1 lakh. ST is shown for a man (Term Loan) "
          "and a woman (AMSY applies while the loan is up to ₹1 lakh).", "",
          "| Cost | SC (NSFDC) | OBC (NBCFDC) | ST man (NSTFDC) | ST woman (NSTFDC) |", "|---|---|---|---|---|"]
    for cost in COSTS:
        cells = [corp_cell(compute_corporation_loan(cost, {"social_category": c, "gender": g, "annual_family_income": LAKH}))
                 for c, g in (("sc", "male"), ("obc", "male"), ("st", "male"), ("st", "female"))]
        L.append(f"| {money(cost)} | " + " | ".join(cells) + " |")
    L.append("")

    L += ["## 3. Family-income limits", "", "Project cost ₹2,29,000.", "",
          "| Category | Income ₹1 lakh | Income ₹4 lakh | Income ₹6 lakh | Not stated |", "|---|---|---|---|---|"]
    for cat in ("sc", "obc", "st"):
        cells = []
        for inc in INCOMES:
            r = compute_corporation_loan(2.29 * LAKH, {"social_category": cat, "annual_family_income": inc, "gender": "male"})
            cells.append("eligible" if r["available"] else r["reason_code"])
        L.append(f"| {CAT_LABEL[cat]} | " + " | ".join(cells) + " |")
    L += ["", "Limits: NSFDC ₹5 lakh, NBCFDC ₹5 lakh, NSTFDC ₹3 lakh (NSTFDC's site also gives ₹98,000 rural / "
          "₹1,20,000 urban; the answer tells the applicant the SCA will confirm). When income is not stated, "
          "the loan is shown with the limit as a condition (\"For: SC applicants with family income up to ₹5,00,000\").", ""]

    L += ["## 4. PMEGP subsidy by applicant", "", "Dairy (allowed activity), project cost ₹2,29,000, age 30.", "",
          "| Applicant | Rural | Urban |", "|---|---|---|"]
    for label, prof in (("General man (not ex-serviceman / PH)", {"social_category": "general", "gender": "male", "special_status": False}),
                        ("General woman", {"social_category": "general", "gender": "female", "special_status": False}),
                        ("SC / ST / OBC / Minority man", {"social_category": "obc", "gender": "male", "special_status": False}),
                        ("General man, ex-serviceman or PH", {"social_category": "general", "gender": "male", "special_status": True}),
                        ("General man, special status not stated", {"social_category": "general", "gender": "male", "special_status": None})):
        cells = []
        for area in ("rural", "urban"):
            r = compute_pmegp(2.29 * LAKH, "dairy", {**prof, "area_type": area, "age": 30})
            cells.append(f"{r['subsidy_pct']:g}% = {money(r['subsidy_amount'])}; own {money(r['own_contribution'])}; "
                         f"bank {money(r['bank_loan'])}" if r["eligible"] else "not computed (asks first)")
        L.append(f"| {label} | " + " | ".join(cells) + " |")
    L += ["", "| Activity | PMEGP result |", "|---|---|"]
    for trade in oracle.TRADES:
        r = compute_pmegp(2.29 * LAKH, trade, {"social_category": "obc", "gender": "female", "area_type": "rural", "age": 30})
        L.append(f"| {trade} | " + ("eligible" if r["eligible"] else "not eligible: " + ", ".join(r["ineligible_codes"])) + " |")
    L += ["", "Age 17 is not eligible (para 4.1(i)); above ₹10 lakh (manufacturing) or ₹5 lakh (other) the applicant "
          "must be 8th pass (para 4.1(iii)); subsidy is computed on at most ₹50 lakh (manufacturing) or ₹20 lakh "
          "(other); above ₹20 lakh for a non-manufacturing unit the amount is left to the DIC.", ""]

    L += ["## 5. MUDRA category by project cost", "", "| Cost | Category | Max loan |", "|---|---|---|"]
    for cost in COSTS:
        r = compute_mudra(cost)
        L.append(f"| {money(cost)} | {r['tier']} | {money(r['max_loan'])} |")
    L += ["", "Tarun Plus (₹10–20 lakh) is only for borrowers who repaid an earlier Tarun loan; the answer says so. "
          "MUDRA's interest rate and own share are set by the bank, so none is shown.", ""]

    L += ["## 6. Freshness of each scheme's terms on the report date", "",
          "| Scheme | Status | Last verified | Review by | Valid until |", "|---|---|---|---|---|"]
    for s in all_statuses():
        L.append(f"| {s['label']} | {s['status']} | {display_date(s['last_verified_on'])} | "
                 f"{display_date(s['review_by'])} | {display_date(s['valid_until'])} |")
    L += ["", "PMEGP is EXPIRED: its approved period ended on 31-03-2026 and no continuation had been published when "
          "last checked. Every PMEGP figure in the bot, the DPR and the website carries that warning.", ""]

    if bad:
        L += ["## Disagreements", ""] + [f"- corporation {c}" for c in corp_bad[:50]] + \
             [f"- PMEGP {c}" for c in pmegp_bad[:50]] + [f"- MUDRA {c}" for c in mudra_bad]
    L += ["", f"Full corporation matrix: `docs/scheme_matrix_corporation.csv` ({len(corp_rows):,} rows)."]

    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(f"Checked {total:,} combinations; {bad} disagree with the oracle.")
    print(f"Wrote {os.path.relpath(out_md, ROOT)} and {os.path.relpath(out_csv, ROOT)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(run())
