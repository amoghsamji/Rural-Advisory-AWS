import pytest
from unittest.mock import patch

from app.retrieval.router import execute_authoritative_routing
from app.finance.corporation_loans import compute_corporation_loan
from app.finance.dscr import calculate_dscr, project_financial_cashflows
from app.finance.formatting import format_inr
from app.retrieval.service import QdrantUnavailableError

"""
Adversarial numerical integrity tests.
The applicant's terms come only from the verified per-category engine (corporation_loans / multi_schemes);
the LLM can never change them, and the router never assumes a project cost or a social category.
"""

SC = {"social_category": "sc", "annual_family_income": 200000}
OBC = {"social_category": "obc", "annual_family_income": 200000}


def _route(query, cost, profile=SC, llm="", side_effect=None):
    kwargs = {"side_effect": side_effect} if side_effect else {"return_value": llm}
    with patch("app.ai.llm_client.call_llm_chat", **kwargs):
        return execute_authoritative_routing(query=query, project_cost=cost, profile=profile)


def test_adversarial_llm_cannot_modify_instalment():
    cost = 240000.0  # NSFDC term loan: 90% = 2,16,000 at 8%, 7 years incl. 6-month moratorium
    det = compute_corporation_loan(cost, SC)
    res = _route("I want to start a dairy with 2 cows costing 240000. What is my EMI?", cost,
                 llm="Sure! For your dairy unit costing ₹2,40,000, the monthly EMI is ₹4,500.")
    fin = res["financial_result"]
    assert fin["quarterly_instalment"] == det["quarterly_instalment"]
    assert fin["emi"] == det["emi"] != 4500.0
    assert format_inr(det["quarterly_instalment"]) in res["answer"]
    assert "4,500" not in res["answer"] or "Authoritative Verification" in res["answer"]


def test_adversarial_llm_cannot_modify_loan_principal():
    cost = 100000.0  # NSFDC micro finance: 90% = 90,000
    res = _route("I want to start a unit costing 100000. What is my loan amount and EMI?", cost,
                 llm="We will give you a 99% loan of ₹99,000.")
    assert res["financial_result"]["loan"] == 90000.0


def test_adversarial_llm_cannot_modify_interest_rate():
    cost = 100000.0  # NSFDC micro finance: 6.5%
    res = _route("I want to start a unit costing 100000. What is my interest rate and EMI?", cost,
                 llm="The interest rate is subsidized at 2.0% p.a.")
    assert res["financial_result"]["rate"] == 6.5


def test_adversarial_llm_cannot_modify_tenure():
    cost = 100000.0  # NSFDC micro finance: 36 months incl. 3-month moratorium
    res = _route("I want to start a unit costing 100000. What is my loan tenure and EMI?", cost,
                 llm="You have 10 years (120 months) to repay.")
    assert res["financial_result"]["tenure"] == 36
    assert res["financial_result"]["repayment_months"] == 33


def test_terms_follow_the_applicants_category_not_a_default():
    cost = 229000.0
    sc = _route("What is my loan for a 229000 dairy?", cost, profile=SC)["financial_result"]
    obc = _route("What is my loan for a 229000 dairy?", cost, profile=OBC)["financial_result"]
    assert sc["agency"] == "NSFDC" and sc["loan"] == 206100.0
    assert obc["agency"] == "NBCFDC" and obc["loan"] == 194650.0


def test_dscr_needs_sourced_income_and_cannot_be_narrated():
    cost = 200000.0
    fin = compute_corporation_loan(cost, SC)
    annual_debt_service = fin["emi"] * 12.0
    expected = calculate_dscr(140000.0, annual_debt_service)
    cash = project_financial_cashflows(cost, fin["emi"], annual_revenue=300000.0, annual_opex=160000.0)
    assert cash["annual_debt_service"] == round(annual_debt_service, 2)
    assert cash["dscr"] == expected
    with pytest.raises(ValueError):
        project_financial_cashflows(cost, fin["emi"], annual_revenue=None, annual_opex=None)


def test_balance_absorbs_statutory_caps():
    fin = compute_corporation_loan(140000.0, SC)  # 90% would be 1,26,000; the cap is 1,25,000
    assert fin["loan"] == 125000.0
    assert fin["loan"] + fin["margin"] == 140000.0


def test_llm_failure_does_not_break_financial_engine():
    cost = 150000.0  # NSFDC term loan (above ₹1.40 lakh): 90% = 1,35,000
    res = _route("I want to start a dairy costing 150000. What is my loan and EMI?", cost,
                 side_effect=RuntimeError("Gemini 429 Quota Exceeded"))
    assert res["financial_result"]["loan"] == 135000.0
    assert res["financial_engine_used"] is True
    assert "1,35,000" in res["answer"]


def test_no_cost_means_no_assumed_cost():
    with patch("app.ai.llm_client.call_llm_chat", return_value=""):
        res = execute_authoritative_routing(query="What is my loan and EMI?", profile=SC)
    assert res["financial_result"] is None
    assert "2,00,000" not in res["answer"]


def test_no_category_means_no_corporation_loan_is_chosen():
    res = _route("What is my loan and EMI for a 229000 dairy?", 229000.0, profile={})
    assert res["financial_result"] is None
    assert res["schemes"]["primary_sca"]["reason_code"] == "category_missing"
    assert "2,06,100" not in res["answer"]  # NSFDC's figure must not be shown to an unknown category


def test_retrieval_failure_does_not_trigger_synthetic_financial_fallback():
    with patch("app.retrieval.router.retrieve_evidence", side_effect=QdrantUnavailableError("Connection refused")):
        res = execute_authoritative_routing("What is the NABARD unit cost for 2 dairy cows?")
        assert res["evidence"] == []
        assert "unavailable" in res["answer"].lower()


def test_missing_benchmark_does_not_trigger_unrelated_substitution():
    res_kirana = execute_authoritative_routing("How much does it cost to start a Kirana store?")
    assert res_kirana["intent"] == "DATA_UNAVAILABLE"
    assert res_kirana["financial_result"] is None
    assert "DATA_NOT_AVAILABLE" in res_kirana["answer"]
    assert "Dairy" not in res_kirana["answer"]
    assert "Poultry" not in res_kirana["answer"]

    res_tailoring = execute_authoritative_routing("What is the cost of starting a tailoring unit?")
    assert res_tailoring["intent"] == "DATA_UNAVAILABLE"
    assert res_tailoring["financial_result"] is None
    assert "DATA_NOT_AVAILABLE" in res_tailoring["answer"]
