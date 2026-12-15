"""
Every combination of applicant profile x project cost x activity, checked against an independent oracle
(tests/scheme_oracle.py) written from the official terms. Asserts the right agency for each category, the
right eligibility, and the exact figures. scripts/scheme_matrix_report.py writes the same matrix out for review.
"""
import itertools
from functools import lru_cache
from unittest.mock import patch

import pytest

from app.finance.corporation_loans import compute_corporation_loan
from app.finance.multi_schemes import compute_mudra, get_all_eligible_schemes
from app.finance.pmegp import compute_pmegp
from app.sources import status as source_status
from tests import scheme_oracle as oracle

LAKH = 100000.0
CATEGORIES = ["general", "sc", "st", "obc", "minority", None]
GENDERS = ["male", "female", "transgender", None]
AREAS = ["rural", "urban", None]
SPECIAL = [True, False, None]
INCOMES = [1.0 * LAKH, 4.0 * LAKH, 6.0 * LAKH, None]  # below all limits / above NSTFDC's / above all / unknown
COSTS = [50000.0, 1.40 * LAKH, 1.40 * LAKH + 1, 2.29 * LAKH, 5 * LAKH, 10 * LAKH, 10 * LAKH + 1,
         20 * LAKH, 20 * LAKH + 1, 25 * LAKH, 50 * LAKH, 50 * LAKH + 1]
AGES = [17, 18, None]
EDUCATION = [True, False, None]
AGENCY_FOR = {"sc": "NSFDC", "obc": "NBCFDC", "st": "NSTFDC", "minority": "NMDFC"}


def _close(a, b):
    return a is None and b is None or (a is not None and b is not None and abs(a - b) < 0.01)


# ---------- corporation loans: category x gender x income x cost ----------
CORP_CASES = list(itertools.product(CATEGORIES, GENDERS, INCOMES, COSTS))


@pytest.mark.parametrize("category,gender,income,cost", CORP_CASES)
def test_corporation_loan_matrix(category, gender, income, cost):
    profile = {"social_category": category, "gender": gender, "annual_family_income": income}
    got = compute_corporation_loan(cost, profile)
    exp = oracle.expected_corporation(cost, category, income, gender)
    assert got["available"] == exp["available"]
    assert got.get("agency") == exp.get("agency")
    if exp["available"]:
        assert got["scheme"] == exp["scheme"]
        for key in ("loan", "margin", "rate", "tenure", "repayment_quarters", "quarterly_instalment"):
            assert _close(got[key], exp[key]), key
        assert got["loan"] + got["margin"] == pytest.approx(cost)
    else:
        assert got["reason_code"] == exp["reason_code"]
        assert not got.get("loan")  # nothing to borrow is ever shown when unavailable


def test_each_category_only_ever_gets_its_own_corporation():
    for category, cost, income, gender in itertools.product(CATEGORIES, COSTS, INCOMES, GENDERS):
        got = compute_corporation_loan(cost, {"social_category": category, "annual_family_income": income, "gender": gender})
        if got["available"]:
            assert got["agency"] == AGENCY_FOR[category]
        if category in (None, "general"):
            assert got["available"] is False and got.get("agency") is None


# ---------- PMEGP: category x gender x area x special status x cost x activity x age x education ----------
def test_pmegp_matrix():
    mismatches = []
    count = 0
    for category, gender, area, special, cost, trade, age, edu in itertools.product(
            CATEGORIES, GENDERS, AREAS, SPECIAL, COSTS, oracle.TRADES, AGES, EDUCATION):
        profile = {"social_category": category, "gender": gender, "area_type": area, "special_status": special,
                   "age": age, "education_8th_pass": edu}
        got = compute_pmegp(cost, trade, profile)
        exp = oracle.expected_pmegp(cost, trade, category, gender, area, special, age, edu)
        count += 1
        ok = got["eligible"] == exp["eligible"]
        if ok and exp["eligible"] is False:
            ok = sorted(got["ineligible_codes"]) == sorted(exp["codes"])
        if ok and exp["eligible"]:
            ok = (got["category_basis"] == ("special" if exp["special"] else "general")
                  and got["subsidy_pct"] == exp["subsidy_pct"]
                  and all(_close(got[k], exp[k]) for k in ("subsidy_amount", "own_contribution", "bank_loan")))
        if ok and exp["eligible"] is None:
            ok = got["subsidy_amount"] is None
        if not ok:
            mismatches.append((category, gender, area, special, cost, trade, age, edu))
    assert count == 6 * 4 * 3 * 3 * len(COSTS) * len(oracle.TRADES) * 3 * 3
    assert mismatches == [], mismatches[:10]


# ---------- MUDRA: cost ----------
@pytest.mark.parametrize("cost", COSTS)
def test_mudra_matrix(cost):
    got = compute_mudra(cost)
    exp = oracle.expected_mudra(cost)
    assert got["tier"] == exp["tier"]
    assert got["possible_tiers"] == exp["possible_tiers"]
    assert got["max_loan"] == exp["max_loan"]
    assert got["interest_rate"] is None and got["margin_money"] is None  # the PIB release states neither


# ---------- the full answer, as the bot builds it ----------
@lru_cache(maxsize=None)
def _cached_status(scheme):
    return source_status.scheme_status(scheme)


def test_combined_schemes_match_the_oracle_and_carry_status():
    with patch("app.finance.multi_schemes.scheme_status", side_effect=lambda key: dict(_cached_status(key))):
        for category, gender, area, income, cost, trade in itertools.product(
                CATEGORIES, ["male", "female"], ["rural", "urban"], INCOMES,
                [50000.0, 2.29 * LAKH, 10 * LAKH, 25 * LAKH], ["dairy", "flour mill", "kirana shop"]):
            profile = {"social_category": category, "gender": gender, "area_type": area,
                       "annual_family_income": income, "special_status": False, "age": 30}
            res = get_all_eligible_schemes(cost, trade=trade, district="Belagavi", profile=profile)
            corp, pmegp, mudra = res["primary_sca"], res["pmegp"], res["mudra"]
            exp_corp = oracle.expected_corporation(cost, category, income, gender)
            assert corp["available"] == exp_corp["available"], (category, income, cost)
            if exp_corp["available"]:
                assert corp["agency"] == exp_corp["agency"] and _close(corp["loan"], exp_corp["loan"])
                assert corp["source_status"]["scheme"] == exp_corp["agency"]
            exp_pmegp = oracle.expected_pmegp(cost, trade, category, gender, area, False, 30, None)
            assert pmegp["eligible"] == exp_pmegp["eligible"]
            assert _close(pmegp["subsidy_amount"], exp_pmegp.get("subsidy_amount"))
            assert pmegp["source_status"]["status"] == source_status.scheme_status("PMEGP")["status"]
            assert mudra["tier"] == oracle.expected_mudra(cost)["tier"]
            assert res["sectoral"] is None  # no unverified trade-specific scheme is ever offered
