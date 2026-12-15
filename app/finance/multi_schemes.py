"""
All schemes for one applicant, from verified rule files only.

Each scheme carries `source_status` (app.sources.status): when it was last verified, whether its terms have
expired, and whether its official page has changed. If a watched figure has disappeared from the official
page (SOURCE_CHANGED), the scheme's figures are withheld instead of shown.
"""
import json
import os
from functools import lru_cache
from typing import Any, Dict, Optional

from app.finance.corporation_loans import compute_corporation_loan
from app.finance.pmegp import compute_pmegp
from app.sources.status import scheme_status, SOURCE_CHANGED

_PIB_RULES = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                          "data", "processed", "schemes", "pmmy_pib_2024_rules.json")


@lru_cache(maxsize=1)
def _mudra_rules() -> Dict[str, Dict[str, Any]]:
    with open(_PIB_RULES, encoding="utf-8") as f:
        return {r["rule_id"]: r for r in json.load(f)["rules"]}


def compute_mudra(cost: float) -> Dict[str, Any]:
    """
    MUDRA loan categories (PIB, 29 Oct 2024). The loan amount is decided by the bank and cannot exceed the
    project cost, so the category is given for a loan up to the project cost. No rate or margin is stated
    by the source, so none is shown.
    """
    rules = _mudra_rules()
    bands = [("Shishu", 0.0, rules["PMMY_SHISHU"]["value"]),
             ("Kishore", rules["PMMY_SHISHU"]["value"], rules["PMMY_KISHORE"]["value"]),
             ("Tarun", rules["PMMY_KISHORE"]["value"], rules["PMMY_TARUN"]["value"]),
             ("Tarun Plus", rules["PMMY_TARUN"]["value"], rules["PMMY_TARUN_PLUS"]["value"])]
    possible = [name for name, low, high in bands if cost > low]
    top = possible[-1] if possible else "Shishu"
    return {
        "name": "Pradhan Mantri MUDRA Yojana (PMMY)",
        "tier": top,
        "possible_tiers": possible,
        "max_loan": min(cost, rules["PMMY_TARUN_PLUS"]["value"]),
        "tarun_plus_condition": top == "Tarun Plus",
        "collateral": "Collateral-free; guaranteed under CGFMU",
        "interest_rate": None,
        "margin_money": None,
        "source_id": "PIB_PMMY_LIMIT_20_LAKH_2024",
        "source_organization": "Ministry of Finance (PIB), 29 October 2024",
        "source_page": 3,
        "verification_status": "VERIFIED_OFFICIAL",
        "not_specified": ["interest rate", "own contribution"],
        "how_to_redeem": ["Apply at any bank branch, or online through the Udyamimitra portal."],
    }


def _withhold(scheme: Dict[str, Any], status: Dict[str, Any], figure_keys) -> Dict[str, Any]:
    """Replace the figures with None and say why; the scheme name and where to apply stay."""
    out = dict(scheme)
    for key in figure_keys:
        if key in out:
            out[key] = [] if isinstance(out[key], list) else None
    out["withheld"] = True
    out["withheld_reason"] = (f"The official page for {status['label']} changed; the terms are being re-verified. "
                              "Ask the office for the current terms.")
    return out


def _with_status(scheme: Dict[str, Any], key: Optional[str], figure_keys) -> Dict[str, Any]:
    if not key:
        return scheme
    status = scheme_status(key)
    scheme["source_status"] = status
    if status["status"] == SOURCE_CHANGED:
        scheme = _withhold(scheme, status, figure_keys)
        scheme["source_status"] = status
    return scheme


_CORP_FIGURES = ("loan", "margin", "margin_pct", "loan_pct", "rate", "tenure", "morat", "repayment_months",
                 "repayment_quarters", "quarterly_instalment", "emi", "income_limit")
_PMEGP_FIGURES = ("subsidy_pct", "subsidy_amount", "own_contribution_pct", "own_contribution", "bank_loan_pct", "bank_loan")
_MUDRA_FIGURES = ("possible_tiers", "max_loan", "tier")


def get_all_eligible_schemes(
    cost: float,
    trade: Optional[str] = None,
    district: Optional[str] = None,
    state: Optional[str] = None,
    available_capital: Optional[float] = None,
    profile: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Every scheme for the applicant, each from its verified rule file:
      - primary_sca: the national corporation for the stated category (NSFDC / NBCFDC / NSTFDC), or why none
      - pmegp: PMEGP for the stated category and area
      - mudra: MUDRA loan categories for the project cost
    Trade-specific schemes are not offered: none of their terms is verified from an official source yet.
    """
    corp = compute_corporation_loan(cost, profile)
    agency = corp.get("agency") if corp.get("agency") in ("NSFDC", "NBCFDC", "NSTFDC") else None
    corp = _with_status(corp, agency, _CORP_FIGURES)
    if corp.get("withheld"):
        corp["available"] = False
        corp["reason_code"] = "source_changed"
        corp["reasons"] = [corp["withheld_reason"]]

    pmegp = _with_status(compute_pmegp(cost, trade, profile), "PMEGP", _PMEGP_FIGURES)
    mudra = _with_status(compute_mudra(cost), "MUDRA", _MUDRA_FIGURES)

    return {
        "cost": cost,
        "trade": trade,
        "district": district,
        "state": state,
        "available_capital": available_capital,
        "profile": profile or {},
        "primary_sca": corp,
        "mudra": mudra,
        "pmegp": pmegp,
        "sectoral": None,
    }
