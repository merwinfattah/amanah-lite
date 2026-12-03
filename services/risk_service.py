"""Rule-based risk flags for one financing application. Pure Python, no AI.

Each flag says what was found (evidence) and which rule triggered it.
Flags are review prompts for a financing officer. They are NOT a credit
score, and nothing here approves, rejects, or certifies Shariah compliance.
"""
from dataclasses import dataclass

from services import financial_service as fs
from services import projection_analysis as pa
from services.company_service import PROFIT_SHARING_AKAD

# --- Thresholds (named so they can be shown, explained and changed) ---
CURRENT_RATIO_HIGH = 1.0      # below: current liabilities exceed current assets
CURRENT_RATIO_CAUTION = 1.2
THIN_MARGIN = 0.03            # net margin below 3%
LEVERAGE_CAUTION = 2.0        # liabilities more than 2x equity
LEVERAGE_HIGH = 3.0
COVERAGE_HIGH = 1.0           # profit does not cover the annual obligation
COVERAGE_CAUTION = 1.25       # little buffer
AMOUNT_VS_EQUITY = 1.0        # financing larger than the owners' equity

CATEGORIES = ["Repayment", "Liquidity", "Profitability", "Leverage", "Projection",
              "Contract / Shariah review", "Data quality"]

# Simple keyword lists. Crude by design: they only prompt a human check.
WORKING_CAPITAL_WORDS = ["working capital", "modal kerja", "salary", "salaries", "gaji",
                         "operational", "operasional", "pay debt", "bayar utang", "refinanc"]
SCREENING_WORDS = ["alcohol", "alkohol", "beer", "bir", "wine", "liquor", "pork", "babi",
                   "gambling", "judi", "casino", "kasino", "tobacco", "rokok", "cigarette",
                   "interest-based", "pinjaman berbunga", "riba", "nightclub", "karaoke"]

PROJECTION_TITLES = {
    "AGGRESSIVE_GROWTH": "Projected growth far above history",
    "MARGIN_JUMP": "Projected margin above anything achieved",
    "COSTS_LAG": "Costs projected to grow much slower than sales",
    "ARITHMETIC": "Projected figures don't add up",
    "SHORT_HISTORY": "Growth cannot be benchmarked",
    "GAP_YEAR": "Gap in projected years",
    "NO_HISTORY": "No actual figures to compare with",
}
PROJECTION_RULES = dict(pa.RULES)


@dataclass(frozen=True)
class RiskFlag:
    key: str           # stable id used to link officer reviews, e.g. "LIQ_LOW" or "PRJ_AGGRESSIVE_GROWTH_2026"
    category: str
    severity: str      # "high" | "caution" | "info"
    title: str
    evidence: str
    rule: str


def _declining(values) -> bool:
    """True if the last three available values fall each year."""
    v = [x for x in values if x is not None][-3:]
    return len(v) == 3 and v[0] > v[1] > v[2]


def _rising(values) -> bool:
    v = [x for x in values if x is not None][-3:]
    return len(v) == 3 and v[0] < v[1] < v[2]


def _contains(text: str, words: list[str]) -> list[str]:
    t = (text or "").lower()
    return [w for w in words if w in t]


def build_risk_flags(company: dict, application: dict, statements: list[dict],
                     projections: list[dict]) -> list[RiskFlag]:
    flags: list[RiskFlag] = []
    add = lambda *a: flags.append(RiskFlag(*a))
    akad = application["akad"]
    statements = sorted(statements, key=lambda s: s["year"])

    # ---------------- Data quality ----------------
    if not statements:
        add("DQ_NO_STATEMENTS", "Data quality", "high", "No financial statements",
            "No actual figures have been entered for this company.",
            "Financial analysis needs at least one year of actual figures.")
        return flags + _contract_flags(company, application, projections)
    if len(statements) < 2:
        add("DQ_SHORT_HISTORY", "Data quality", "caution", "Only one year of history",
            f"Only {statements[0]['year']} is available.",
            "At least 2 years (ideally 3) are needed to judge trends.")
    latest = statements[-1]
    if any(latest.get(f) is None for f in ("current_assets", "current_liabilities", "total_assets",
                                           "total_liabilities", "equity")):
        add("DQ_MISSING_BALANCE_SHEET", "Data quality", "caution", "Incomplete balance sheet",
            f"Some balance sheet figures for {latest['year']} are missing.",
            "Liquidity and leverage can't be fully assessed without a complete balance sheet.")
    for s in statements:
        msg = fs.balance_check(s)
        if msg:
            add(f"DQ_UNBALANCED_{s['year']}", "Data quality", "caution", "Balance sheet doesn't balance",
                msg, "Total assets should equal total liabilities plus equity.")

    rows = fs.calculate_metrics(statements)
    series = lambda k: [r["metrics"][k].value for r in rows]
    m = rows[-1]["metrics"]
    y = latest["year"]

    # ---------------- Liquidity ----------------
    cr = m["current_ratio"]
    if cr.available and cr.value < CURRENT_RATIO_HIGH:
        add("LIQ_BELOW_ONE", "Liquidity", "high", "Short-term obligations exceed short-term assets",
            f"Current ratio {cr.value:.2f}x in {y}.",
            f"Current ratio below {CURRENT_RATIO_HIGH:.1f}x.")
    elif cr.available and cr.value < CURRENT_RATIO_CAUTION:
        add("LIQ_THIN", "Liquidity", "caution", "Thin liquidity buffer",
            f"Current ratio {cr.value:.2f}x in {y}.",
            f"Current ratio below {CURRENT_RATIO_CAUTION:.1f}x.")
    if _declining(series("current_ratio")):
        add("LIQ_DECLINING", "Liquidity", "caution", "Liquidity falling every year",
            "Current ratio: " + " → ".join(f"{v:.2f}x" for v in series("current_ratio")[-3:] if v is not None) + ".",
            "Current ratio fell in each of the last two years.")

    # ---------------- Profitability ----------------
    npm = m["net_profit_margin"]
    if latest["net_profit"] < 0:
        add("PRF_LOSS", "Profitability", "high", "Loss in the latest year",
            f"Net loss of {abs(latest['net_profit']):,.0f} IDR in {y}.".replace(",", "."),
            "Latest net profit is negative.")
    elif npm.available and npm.value < THIN_MARGIN:
        add("PRF_THIN_MARGIN", "Profitability", "caution", "Very thin profit margin",
            f"Net margin {npm.value:.1%} in {y}.", f"Net margin below {THIN_MARGIN:.0%}.")
    if _declining(series("net_profit_margin")):
        add("PRF_DECLINING", "Profitability", "caution", "Margin falling every year",
            "Net margin: " + " → ".join(f"{v:.1%}" for v in series("net_profit_margin")[-3:] if v is not None) + ".",
            "Net margin fell in each of the last two years.")

    # ---------------- Leverage ----------------
    de = m["debt_to_equity"]
    if latest.get("equity") is not None and latest["equity"] <= 0:
        add("LEV_NEGATIVE_EQUITY", "Leverage", "high", "Negative or zero equity",
            f"Equity {latest['equity']:,.0f} IDR in {y}: liabilities exceed assets.".replace(",", "."),
            "Equity at or below zero.")
    elif de.available and de.value > LEVERAGE_HIGH:
        add("LEV_VERY_HIGH", "Leverage", "high", "Very high leverage",
            f"Liabilities {de.value:.2f}x equity in {y}.", f"Liabilities-to-equity above {LEVERAGE_HIGH:.1f}x.")
    elif de.available and de.value > LEVERAGE_CAUTION:
        add("LEV_HIGH", "Leverage", "caution", "High leverage",
            f"Liabilities {de.value:.2f}x equity in {y}.", f"Liabilities-to-equity above {LEVERAGE_CAUTION:.1f}x.")
    if _rising(series("debt_to_equity")):
        add("LEV_RISING", "Leverage", "caution", "Leverage rising every year",
            "Liabilities-to-equity: " + " → ".join(f"{v:.2f}x" for v in series("debt_to_equity")[-3:] if v is not None) + ".",
            "Liabilities-to-equity rose in each of the last two years.")
    if latest.get("equity") and latest["equity"] > 0 and application["requested_amount"] / latest["equity"] > AMOUNT_VS_EQUITY:
        add("LEV_AMOUNT_VS_EQUITY", "Leverage", "caution", "Financing larger than owners' equity",
            f"Requested {application['requested_amount']:,.0f} IDR vs equity {latest['equity']:,.0f} IDR.".replace(",", "."),
            "Requested amount exceeds the company's equity.")

    # ---------------- Repayment ----------------
    ob = fs.annual_obligation(application["requested_amount"], application["tenor_months"], akad,
                              application["expected_margin_pct"])
    cov = fs.coverage_for(latest["net_profit"], ob, akad, application.get("bank_nisbah_pct"))
    basis = ("capital return paid from profit left after the bank's profit share" if akad in PROFIT_SHARING_AKAD
             else "principal + margin")
    if ob.available and not cov.available:
        add("REP_NOT_COVERED", "Repayment", "high", "Latest profit cannot cover payments",
            f"{cov.note}. Estimated annual obligation {ob.value:,.0f} IDR ({basis}).".replace(",", "."),
            "Repayment coverage cannot be positive.")
    elif cov.available and cov.value < COVERAGE_HIGH:
        add("REP_BELOW_ONE", "Repayment", "high", "Profit does not cover the annual obligation",
            f"Coverage {cov.value:.2f}x: {y} profit {latest['net_profit']:,.0f} IDR vs obligation "
            f"{ob.value:,.0f} IDR per year ({basis}).".replace(",", "."),
            f"Repayment coverage below {COVERAGE_HIGH:.1f}x.")
    elif cov.available and cov.value < COVERAGE_CAUTION:
        add("REP_THIN", "Repayment", "caution", "Little buffer for repayment",
            f"Coverage {cov.value:.2f}x ({basis}).", f"Repayment coverage below {COVERAGE_CAUTION:.2f}x.")

    # ---------------- Projection ----------------
    for f in pa.assess_projections(statements, projections):
        key = f"PRJ_{f.code}" + (f"_{f.year}" if f.year else "")
        rule_name = {"AGGRESSIVE_GROWTH": "Aggressive growth", "MARGIN_JUMP": "Margin jump",
                     "COSTS_LAG": "Costs lag sales", "ARITHMETIC": "Arithmetic",
                     "SHORT_HISTORY": "Short history"}.get(f.code)
        add(key, "Projection", f.severity, PROJECTION_TITLES.get(f.code, f.code), f.message,
            PROJECTION_RULES.get(rule_name, "See projection rules."))

    return flags + _contract_flags(company, application, projections)


def _contract_flags(company: dict, application: dict, projections: list[dict]) -> list[RiskFlag]:
    """Contract-fit and Shariah-screening prompts. These never decide compliance."""
    flags = []
    add = lambda *a: flags.append(RiskFlag(*a))
    akad = application["akad"]
    purpose = application.get("purpose") or ""
    text = " ".join([company.get("business_description") or "", purpose, company.get("name") or ""])
    review = "Refer to qualified Shariah personnel; this tool does not determine compliance."

    hits = _contains(purpose, WORKING_CAPITAL_WORDS)
    if akad == "Murabahah" and hits:
        add("SHR_MURABAHAH_PURPOSE", "Contract / Shariah review", "caution",
            "Murabahah purpose may not be an asset purchase",
            f"Purpose mentions: {', '.join(hits)}. Murabahah is a sale of a specific asset.",
            "Murabahah selected but purpose reads like working capital or debt repayment. " + review)
    if akad == "Ijarah" and hits:
        add("SHR_IJARAH_PURPOSE", "Contract / Shariah review", "caution",
            "Ijarah purpose may not be a lease of an asset",
            f"Purpose mentions: {', '.join(hits)}. Ijarah is the lease of a specific asset.",
            "Ijarah selected but purpose reads like working capital. " + review)
    if akad in PROFIT_SHARING_AKAD and not projections:
        add("SHR_NO_PROJECTIONS", "Contract / Shariah review", "caution",
            f"{akad} without projections",
            f"The bank's return under {akad} depends on the business's future profit, but no projections were submitted.",
            "Profit-sharing contracts need projections to estimate the bank's share.")
    if akad == "Mudharabah":
        add("SHR_MUDHARABAH_LOSS", "Contract / Shariah review", "info",
            "Bank bears the capital loss under Mudharabah",
            "If the business loses money without negligence by the manager, the bank as capital provider bears the loss.",
            "Mudharabah structure: requires close monitoring and reliable reporting.")
    screening = _contains(text, SCREENING_WORDS)
    if screening:
        add("SHR_ACTIVITY_SCREENING", "Contract / Shariah review", "caution",
            "Business activity needs Shariah screening",
            f"Description or purpose mentions: {', '.join(screening)}.",
            "Keyword match on business activity. " + review)
    return flags


contract_flags = _contract_flags  # public name, used by the contract comparison


def severity_counts(flags: list[RiskFlag]) -> dict:
    return {s: sum(1 for f in flags if f.severity == s) for s in ("high", "caution", "info")}


THRESHOLD_TEXT = [
    ("Current ratio", f"high below {CURRENT_RATIO_HIGH:.1f}x, caution below {CURRENT_RATIO_CAUTION:.1f}x, caution if falling 2 years in a row"),
    ("Net margin", f"high if a loss, caution below {THIN_MARGIN:.0%}, caution if falling 2 years in a row"),
    ("Liabilities-to-equity", f"high if equity ≤ 0 or above {LEVERAGE_HIGH:.1f}x, caution above {LEVERAGE_CAUTION:.1f}x or rising 2 years in a row"),
    ("Financing vs equity", f"caution if the requested amount exceeds {AMOUNT_VS_EQUITY:.0%} of equity"),
    ("Repayment coverage", f"high below {COVERAGE_HIGH:.1f}x, caution below {COVERAGE_CAUTION:.2f}x"),
    ("Projections", "the five projection rules from the Projections page"),
    ("Contract / Shariah", "keyword checks on purpose and business description, and contract-specific prompts; always referred to qualified Shariah personnel"),
]
