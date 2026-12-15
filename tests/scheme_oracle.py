"""
Independent oracle for scheme matching: what each applicant should get, written from the official pages
directly (literal values below), NOT read from the rule files the engine uses. If a rule file or the engine
drifts from the official terms, the matrix test disagrees with it.

Official sources (saved copies listed in data/manifests/sources_manifest.json):
- NSFDC  nsfdc.nic.in/scheme and /eligibility-requirements (last updated 23.09.2026)
- NBCFDC Pattern of Finance w.e.f. 01.04.2025 and the Individual Loan Scheme page
- NSTFDC Term Loan, AMSY and Lending Norms pages (undated)
- PMEGP  Revised Guidelines dated 07-12-2023 (paras 3.2, 4.1, 8.1, 30)
- MUDRA  PIB backgrounder of 29-10-2024
"""
from typing import Any, Dict, Optional

LAKH = 100000.0

# ---------- corporation loans ----------
NSFDC = {"income_max": 5 * LAKH,
         "mfs": {"cost_max": 1.40 * LAKH, "pct": 90.0, "loan_max": 1.25 * LAKH, "rate": 6.5, "tenure": 36, "morat": 3},
         "tl": {"cost_max": 50 * LAKH, "pct": 90.0, "loan_max": 45 * LAKH, "rate": 8.0, "tenure": 84, "morat": 6}}
NBCFDC = {"income_max": 5 * LAKH, "pct": 85.0, "loan_max": 25 * LAKH,
          "slab1_max": 1.25 * LAKH, "slab1": (7.0, 48, 3), "slab2": (8.0, 84, 3)}
NSTFDC = {"income_max": 3 * LAKH, "cost_max": 50 * LAKH, "pct": 90.0, "tenure": 60,
          "amsy_rate_max_loan": 1 * LAKH, "amsy_rate": 4.0,
          "slabs": [(5 * LAKH, 6.0), (10 * LAKH, 8.0), (None, 10.0)]}


def quarterly_instalment(principal: float, annual_rate: float, quarters: int) -> float:
    r = annual_rate / 400.0
    return principal * r / (1 - (1 + r) ** -quarters)


def _terms(agency: str, scheme: str, cost: float, loan: float, rate: float, tenure: int, morat: int) -> Dict[str, Any]:
    quarters = (tenure - morat) // 3
    return {"available": True, "agency": agency, "scheme": scheme, "loan": round(loan, 2),
            "margin": round(cost - loan, 2), "rate": rate, "tenure": tenure,
            "repayment_quarters": quarters,
            "quarterly_instalment": round(quarterly_instalment(loan, rate, quarters), 2)}


def _none(reason: str, agency: Optional[str] = None) -> Dict[str, Any]:
    return {"available": False, "agency": agency, "reason_code": reason}


def expected_corporation(cost: float, category: Optional[str], income: Optional[float],
                         gender: Optional[str]) -> Dict[str, Any]:
    if category == "sc":
        if income is not None and income > NSFDC["income_max"]:
            return _none("income_above_limit", "NSFDC")
        for key, scheme in (("mfs", "NSFDC_MICRO_FINANCE"), ("tl", "NSFDC_TERM_LOAN")):
            t = NSFDC[key]
            if cost <= t["cost_max"]:
                loan = min(cost * t["pct"] / 100, t["loan_max"])
                return _terms("NSFDC", scheme, cost, loan, t["rate"], t["tenure"], t["morat"])
        return _none("cost_above_ceiling", "NSFDC")
    if category == "obc":
        if income is not None and income > NBCFDC["income_max"]:
            return _none("income_above_limit", "NBCFDC")
        loan = min(cost * NBCFDC["pct"] / 100, NBCFDC["loan_max"])
        rate, tenure, morat = NBCFDC["slab1"] if loan <= NBCFDC["slab1_max"] else NBCFDC["slab2"]
        return _terms("NBCFDC", "NBCFDC_INDIVIDUAL", cost, loan, rate, tenure, morat)
    if category == "st":
        if income is not None and income > NSTFDC["income_max"]:
            return _none("income_above_limit", "NSTFDC")
        if cost > NSTFDC["cost_max"]:
            return _none("cost_above_ceiling", "NSTFDC")
        loan = cost * NSTFDC["pct"] / 100
        if gender == "female" and loan <= NSTFDC["amsy_rate_max_loan"]:
            return _terms("NSTFDC", "NSTFDC_AMSY", cost, loan, NSTFDC["amsy_rate"], NSTFDC["tenure"], 0)
        rate = next(p for cap, p in NSTFDC["slabs"] if cap is None or loan <= cap)
        return _terms("NSTFDC", "NSTFDC_TERM_LOAN", cost, loan, rate, NSTFDC["tenure"], 0)
    if category == "minority":
        return _none("not_verified", "NMDFC")
    if category == "general":
        return _none("no_corporation_for_category")
    return _none("category_missing")


# ---------- PMEGP ----------
PMEGP_RATES = {("rural", True): (35.0, 5.0), ("rural", False): (25.0, 10.0),
               ("urban", True): (25.0, 5.0), ("urban", False): (15.0, 10.0)}
PMEGP_BANK = {True: 95.0, False: 90.0}
PMEGP_CAP = {"manufacturing": 50 * LAKH, "other": 20 * LAKH}
PMEGP_EDU_THRESHOLD = {"manufacturing": 10 * LAKH, "other": 5 * LAKH}
PMEGP_MIN_AGE = 18

# Test trades and the guideline class each one falls in (para 4.1(iv) trading; para 30(iv) animal husbandry)
TRADES = {
    "flour mill": "manufacturing",
    "tailoring": "manufacturing",
    "dairy": "allowed_animal_husbandry",
    "goat rearing": "excluded_animal_husbandry",
    "kirana shop": "trading",
    "mobile repair service": "other",
}


def expected_pmegp(cost: float, trade: str, category: Optional[str], gender: Optional[str], area: Optional[str],
                   special_status: Optional[bool], age: Optional[int], education_8th: Optional[bool]) -> Dict[str, Any]:
    cls = TRADES[trade]
    sector = "manufacturing" if cls == "manufacturing" else "other"
    reasons = []
    if age is not None and age < PMEGP_MIN_AGE:
        reasons.append("age")
    if cls == "trading":
        reasons.append("trading")
    if cls == "excluded_animal_husbandry":
        reasons.append("animal_husbandry")
    if education_8th is False and cost > PMEGP_EDU_THRESHOLD[sector]:
        reasons.append("education")
    if reasons:
        return {"eligible": False, "codes": reasons}

    if category in ("sc", "st", "obc", "minority") or gender in ("female", "transgender") or special_status is True:
        special = True
    elif category == "general" and gender == "male" and special_status is False:
        special = False
    else:
        special = None
    if special is None or area not in ("rural", "urban"):
        return {"eligible": None, "subsidy_amount": None}

    subsidy_pct, own_pct = PMEGP_RATES[(area, special)]
    if sector == "manufacturing":
        base = min(cost, PMEGP_CAP["manufacturing"])
    else:
        base = cost if cost <= PMEGP_CAP["other"] else None
    return {"eligible": True, "special": special, "subsidy_pct": subsidy_pct,
            "subsidy_amount": round(base * subsidy_pct / 100, 2) if base is not None else None,
            "own_contribution": round(cost * own_pct / 100, 2),
            "bank_loan": round(cost * PMEGP_BANK[special] / 100, 2)}


# ---------- MUDRA ----------
MUDRA_BANDS = [("Shishu", 0.0, 0.5 * LAKH), ("Kishore", 0.5 * LAKH, 5 * LAKH),
               ("Tarun", 5 * LAKH, 10 * LAKH), ("Tarun Plus", 10 * LAKH, 20 * LAKH)]


def expected_mudra(cost: float) -> Dict[str, Any]:
    possible = [name for name, low, _ in MUDRA_BANDS if cost > low]
    return {"tier": possible[-1], "possible_tiers": possible, "max_loan": min(cost, 20 * LAKH)}
