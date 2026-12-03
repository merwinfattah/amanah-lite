"""Compare the same financing application under all four contracts.

Shows who carries which risk: under Murabahah / Ijarah the bank's return is fixed and the
customer must pay regardless of results; under Musyarakah / Mudharabah the bank's return
moves with the business, so the bank itself carries the projection risk.
Pure Python, uses the same tested functions as the rest of the app. No recommendation is made.
"""
from services import financial_service as fs
from services import projection_analysis as pa
from services import risk_service as rs
from services.akad_service import AKAD_GUIDE
from services.company_service import AKAD_OPTIONS, ASSET_BASED_AKAD, PROFIT_SHARING_AKAD

SCENARIO_ORDER = ["optimistic", "base", "pessimistic", "actual"]
LEASE_WORDS = ["lease", "leasing", "rent", "sewa"]
PURCHASE_WORDS = ["buy", "purchase", "beli", "pembelian"]


def scenario_profits(statements: list[dict], projections: list[dict]) -> dict:
    """{scenario: (year, net_profit)} for the first projected year,
    or {"actual": (year, profit)} when there are no projections."""
    scenarios = pa.build_scenarios(statements, projections)
    if scenarios:
        return {name: (rows[0]["year"], rows[0]["net_profit"]) for name, rows in scenarios.items()}
    if statements:
        latest = sorted(statements, key=lambda s: s["year"])[-1]
        return {"actual": (latest["year"], latest["net_profit"])}
    return {}


def contract_fit(akad: str, company: dict, application: dict, projections: list[dict]) -> list:
    """Rule-based fit issues if this application used `akad`. Same rules as the Risk review,
    plus: asset-based contracts need a described asset."""
    variant = {**application, "akad": akad}
    issues = list(rs.contract_flags(company, variant, projections))
    purpose = (application.get("purpose") or "").lower()
    if akad == "Murabahah" and any(w in purpose for w in LEASE_WORDS):
        issues.append(rs.RiskFlag("CMP_LEASE_WORDING", "Contract / Shariah review", "info",
                                  "Purpose describes a lease",
                                  "The purpose mentions leasing; Ijarah describes a lease directly, Murabahah is a sale.",
                                  "Keyword match on purpose."))
    if akad == "Ijarah" and any(w in purpose for w in PURCHASE_WORDS):
        issues.append(rs.RiskFlag("CMP_PURCHASE_WORDING", "Contract / Shariah review", "info",
                                  "Purpose describes a purchase",
                                  "The purpose mentions buying; Murabahah describes a sale directly, Ijarah is a lease.",
                                  "Keyword match on purpose."))
    if akad in ASSET_BASED_AKAD and not (application.get("asset_description") or "").strip():
        issues.insert(0, rs.RiskFlag("CMP_NO_ASSET", "Contract / Shariah review", "caution",
                                     "No specific asset described",
                                     f"{akad} needs a specific asset, but the application describes none.",
                                     f"{akad} is tied to a specific asset."))
    return issues


def compare(company: dict, application: dict, statements: list[dict], projections: list[dict],
            margin_pct: float, nisbah_pct: float) -> dict:
    """Everything needed for the comparison table and chart.

    margin_pct: assumed annual margin / ujrah for Murabahah and Ijarah.
    nisbah_pct: assumed bank profit-sharing ratio for Musyarakah and Mudharabah.
    """
    amount, tenor = application["requested_amount"], application["tenor_months"]
    profits = scenario_profits(statements, projections)
    result = {"scenarios": profits, "contracts": {}}

    for akad in AKAD_OPTIONS:
        ob = fs.annual_obligation(amount, tenor, akad, margin_pct if akad in ASSET_BASED_AKAD else None)
        per_scenario = {}
        for name, (year, profit) in profits.items():
            if akad in ASSET_BASED_AKAD:
                bank_return = amount * margin_pct / 100     # flat margin / ujrah income per year
                variable_share = 0.0
            else:
                variable_share = pa.bank_profit_share(profit, nisbah_pct)
                bank_return = variable_share
            paid_to_bank = (ob.value or 0) + variable_share
            per_scenario[name] = {
                "year": year,
                "profit": profit,
                # Profit left after the bank's profit share, divided by the fixed annual payment.
                # Identical to the normal coverage for Murabahah / Ijarah (no profit share).
                "coverage": fs.coverage_for(profit, ob, akad, nisbah_pct),
                "bank_return": bank_return,
                "paid_to_bank": paid_to_bank,
                "surplus": profit - paid_to_bank,     # negative = shortfall for the customer
            }
        guide = AKAD_GUIDE[akad]
        result["contracts"][akad] = {
            "type": guide["type"],
            "obligation": ob,
            "return_type": "Fixed margin / ujrah" if akad in ASSET_BASED_AKAD else "Share of actual profit",
            "loss": guide["loss"],
            "scenarios": per_scenario,
            "fit": contract_fit(akad, company, application, projections),
        }
    return result


def bank_return_spread(contract: dict) -> float | None:
    """How much the bank's annual return moves between the best and worst scenario.
    Zero for fixed-return contracts: there the customer carries the projection risk."""
    values = [s["bank_return"] for s in contract["scenarios"].values()]
    return (max(values) - min(values)) if values else None
