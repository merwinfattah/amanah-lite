"""Deterministic financial calculations. Pure Python: no database, no AI.

Every metric returns a MetricResult. When a metric can't be calculated
(missing data, zero denominator, not enough history), value is None and
`note` explains why, so the UI never shows a misleading number.
"""
from dataclasses import dataclass

from services.company_service import ASSET_BASED_AKAD, PROFIT_SHARING_AKAD

MIN_YEARS_FOR_GROWTH = 2
RECOMMENDED_YEARS = 3


@dataclass(frozen=True)
class MetricResult:
    key: str
    value: float | None
    note: str = ""

    @property
    def available(self) -> bool:
        return self.value is not None


# What each metric means and where it can mislead. Shown in the UI and
# later passed to the AI as context.
METRIC_INFO = {
    "current_ratio": {
        "label": "Current ratio",
        "formula": "Current assets ÷ Current liabilities",
        "meaning": "Can the business pay its short-term obligations with its short-term assets? Above 1.0x means current assets exceed current liabilities.",
        "limitation": "Inventory and receivables count as current assets even if they are slow to turn into cash. A single year-end figure may not reflect seasonal swings.",
    },
    "net_profit_margin": {
        "label": "Net profit margin",
        "formula": "Net profit ÷ Revenue",
        "meaning": "How much of each rupiah of sales remains as profit after all costs.",
        "limitation": "Normal margins differ widely by industry (trading is thin, services higher). Profit is not the same as cash received.",
    },
    "debt_to_equity": {
        "label": "Liabilities-to-equity",
        "formula": "Total liabilities ÷ Equity",
        "meaning": "How much the business relies on obligations to others versus the owners' own capital. Higher means more leverage.",
        "limitation": "Includes all liabilities, not only financing (e.g. trade payables). Meaningless when equity is zero or negative — which is itself a serious warning sign.",
    },
    "roa": {
        "label": "Return on assets (ROA)",
        "formula": "Net profit ÷ Total assets",
        "meaning": "How efficiently the business turns its assets into profit.",
        "limitation": "Uses year-end assets rather than the average over the year. Asset-light businesses naturally show higher ROA.",
    },
    "revenue_growth": {
        "label": "Revenue growth (YoY)",
        "formula": "(Revenue this year − Revenue last year) ÷ Revenue last year",
        "meaning": "How fast sales are growing compared with the previous year.",
        "limitation": "Needs the immediately preceding year. One unusual year (a big one-off order) can distort it; look at the trend, not one number.",
    },
}


def _ratio(key, numerator, denominator, *, negative_denominator_note=None) -> MetricResult:
    if numerator is None or denominator is None:
        return MetricResult(key, None, "Missing data")
    if denominator == 0:
        return MetricResult(key, None, "Denominator is zero")
    if denominator < 0:
        return MetricResult(key, None, negative_denominator_note or "Negative denominator — not meaningful")
    return MetricResult(key, numerator / denominator)


def current_ratio(s: dict) -> MetricResult:
    return _ratio("current_ratio", s.get("current_assets"), s.get("current_liabilities"))


def net_profit_margin(s: dict) -> MetricResult:
    return _ratio("net_profit_margin", s.get("net_profit"), s.get("revenue"))


def debt_to_equity(s: dict) -> MetricResult:
    return _ratio(
        "debt_to_equity", s.get("total_liabilities"), s.get("equity"),
        negative_denominator_note="Negative equity (liabilities exceed assets) — ratio not meaningful; serious warning sign",
    )


def roa(s: dict) -> MetricResult:
    return _ratio("roa", s.get("net_profit"), s.get("total_assets"))


def revenue_growth(current: dict, previous: dict | None) -> MetricResult:
    if previous is None:
        return MetricResult("revenue_growth", None, "No previous year to compare")
    if previous.get("year") != current.get("year", 0) - 1:
        return MetricResult("revenue_growth", None, f"Year {current.get('year', 0) - 1} is missing")
    if previous.get("revenue") is not None and previous["revenue"] <= 0:
        return MetricResult("revenue_growth", None, "Previous revenue is zero — growth not meaningful")
    return _ratio("revenue_growth", _diff(current.get("revenue"), previous.get("revenue")), previous.get("revenue"))


def _diff(a, b):
    return None if a is None or b is None else a - b


def calculate_metrics(statements: list[dict]) -> list[dict]:
    """Metrics for every year, oldest first: [{"year": 2023, "metrics": {key: MetricResult}}]."""
    ordered = sorted(statements, key=lambda s: s["year"])
    results = []
    for i, s in enumerate(ordered):
        previous = ordered[i - 1] if i > 0 else None
        results.append({
            "year": s["year"],
            "metrics": {
                "current_ratio": current_ratio(s),
                "net_profit_margin": net_profit_margin(s),
                "debt_to_equity": debt_to_equity(s),
                "roa": roa(s),
                "revenue_growth": revenue_growth(s, previous),
            },
        })
    return results


def history_status(statements: list[dict]) -> str:
    """Plain-language note on whether there is enough history to judge trends."""
    n = len(statements)
    if n == 0:
        return "No financial statements yet."
    if n < MIN_YEARS_FOR_GROWTH:
        return "Only 1 year of data: growth and trends cannot be assessed."
    if n < RECOMMENDED_YEARS:
        return f"{n} years of data: growth can be calculated, but {RECOMMENDED_YEARS}+ years are recommended to judge a trend."
    return f"{n} years of data available."


def balance_check(s: dict, tolerance: float = 0.01) -> str | None:
    """Warn if Assets ≠ Liabilities + Equity (beyond 1%). Returns a message or None."""
    ta, tl, eq = s.get("total_assets"), s.get("total_liabilities"), s.get("equity")
    if None in (ta, tl, eq) or ta == 0:
        return None
    gap = ta - (tl + eq)
    if abs(gap) / abs(ta) > tolerance:
        return (f"Balance sheet does not balance for {s.get('year')}: total assets differ from "
                f"liabilities + equity by {gap:,.0f} IDR. Check the figures.")
    return None


# --- Repayment capacity ----------------------------------------------------

def annual_obligation(amount: int, tenor_months: int, akad: str, margin_pct: float | None) -> MetricResult:
    """Estimated amount the customer must pay the bank per year.

    Murabahah / Ijarah: principal + flat annual margin (or ujrah), spread over the tenor.
      Simplification: real contracts fix the total sale price / rental schedule up front.
    Musyarakah / Mudharabah: return of the bank's capital only. The bank's profit share
      depends on actual results, so it is not a fixed obligation and is excluded here.
    """
    key = "annual_obligation"
    if not amount or amount <= 0 or not tenor_months or tenor_months <= 0:
        return MetricResult(key, None, "Missing amount or tenor")
    years = tenor_months / 12
    if akad in ASSET_BASED_AKAD:
        if margin_pct is None:
            return MetricResult(key, None, "Missing margin / ujrah")
        total = amount * (1 + margin_pct / 100 * years)
        return MetricResult(key, total / years, "Principal + flat margin / ujrah, per year")
    if akad in PROFIT_SHARING_AKAD:
        return MetricResult(key, amount / years,
                            "Capital return only; profit share varies with actual results")
    return MetricResult(key, None, "Unknown akad")


def repayment_coverage(net_profit: int | None, obligation: MetricResult) -> MetricResult:
    """Latest net profit ÷ annual obligation. Above 1.0x = profit covers the payments."""
    key = "repayment_coverage"
    if not obligation.available:
        return MetricResult(key, None, obligation.note)
    if net_profit is None:
        return MetricResult(key, None, "No financial statements")
    if net_profit <= 0:
        return MetricResult(key, None, "Latest year is a loss — profit cannot cover payments")
    return _ratio(key, net_profit, obligation.value)


def coverage_for(net_profit, obligation: MetricResult, akad: str, nisbah_pct: float | None) -> MetricResult:
    """Repayment coverage used everywhere in the app.

    Murabahah / Ijarah: net profit ÷ annual obligation.
    Musyarakah / Mudharabah: the bank's profit share is paid out of the same profit, so only the
    profit left after that share is available for the capital return.
    """
    if net_profit is not None and akad in PROFIT_SHARING_AKAD and nisbah_pct and net_profit > 0:
        net_profit = net_profit - net_profit * nisbah_pct / 100
    return repayment_coverage(None if net_profit is None else round(net_profit), obligation)


REPAYMENT_INFO = {
    "label": "Repayment coverage",
    "formula": "Latest net profit ÷ Estimated annual obligation (for Musyarakah / Mudharabah: profit after the bank's profit share ÷ capital return)",
    "meaning": "Does the business currently earn enough to cover the yearly payments on this financing? Below 1.0x means it does not, based on last year's profit.",
    "limitation": "Uses net profit as a stand-in for cash flow (no cash-flow statement in this prototype) and ignores the customer's other existing obligations. Margin is treated as flat.",
}
