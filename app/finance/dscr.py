from typing import Dict, Any

def calculate_dscr(net_annual_operating_income: float, annual_debt_service: float) -> float:
    """
    Calculate Debt Service Coverage Ratio (DSCR).
    DSCR = Net Annual Operating Income / Annual Debt Service
    """
    if annual_debt_service <= 0:
        return 9.99
    dscr = net_annual_operating_income / annual_debt_service
    return round(dscr, 2)

def project_financial_cashflows(
    project_cost: float,
    monthly_emi: float,
    annual_revenue: float,
    annual_opex: float
) -> Dict[str, Any]:
    """
    Cash flow and DSCR from the applicant's own stated revenue and operating costs.
    No default ratios: without real figures there is no DSCR (the DPR says "not computed").
    """
    if annual_revenue is None or annual_opex is None:
        raise ValueError("Annual revenue and operating costs must come from the applicant; they are never estimated.")
    annual_debt_service = monthly_emi * 12.0

    net_annual_income = annual_revenue - annual_opex
    dscr = calculate_dscr(net_annual_income, annual_debt_service)

    return {
        "project_cost": project_cost,
        "annual_revenue": round(annual_revenue, 2),
        "annual_opex": round(annual_opex, 2),
        "net_annual_income": round(net_annual_income, 2),
        "annual_debt_service": round(annual_debt_service, 2),
        "dscr": dscr,
        "is_bankable": dscr >= 1.25
    }
