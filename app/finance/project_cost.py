"""
The range of project costs the advisor accepts.

The ceiling is the largest project any covered scheme finances, read from the verified rule files
(NSFDC / NSTFDC term loans: units up to ₹50 lakh; PMEGP manufacturing: ₹50 lakh). The floor is only a
sanity check against typos ("2" instead of "2 lakh"); it is not a scheme rule.
"""
import json
import os
from functools import lru_cache

_SCHEMES = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "data", "processed", "schemes")

MIN_PROJECT_COST = 5000.0


def _rule(filename: str, rule_id: str) -> float:
    with open(os.path.join(_SCHEMES, filename), encoding="utf-8") as f:
        return float(next(r["value"] for r in json.load(f)["rules"] if r["rule_id"] == rule_id))


@lru_cache(maxsize=1)
def max_project_cost() -> float:
    return max(_rule("nsfdc_rules.json", "NSFDC_TL_MAX_UNIT_COST"),
               _rule("nstfdc_rules.json", "NSTFDC_TL_MAX_UNIT_COST"),
               _rule("pmegp_rules.json", "PMEGP_MAX_PROJECT_COST_MANUFACTURING"))


MAX_PROJECT_COST = max_project_cost()


def validate_project_cost(project_cost) -> None:
    """Raise ValueError for a cost that is not a number or is outside the range above."""
    if project_cost is None or isinstance(project_cost, bool) or not isinstance(project_cost, (int, float)):
        raise ValueError("Project cost must be a valid number.")
    if project_cost < MIN_PROJECT_COST:
        raise ValueError(f"Project cost of ₹{project_cost:,.2f} is below the minimum of ₹{MIN_PROJECT_COST:,.2f}.")
    if project_cost > MAX_PROJECT_COST:
        raise ValueError(f"Project cost of ₹{project_cost:,.2f} is above ₹{MAX_PROJECT_COST:,.2f}, the largest "
                         "project the covered schemes finance.")
