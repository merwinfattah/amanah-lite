"""Projection assessment: compares a company's forecasts with its own history.
Pure Python, no database, no AI. Every flag states the rule that triggered it.

The thresholds below are deliberately simple and visible. They are review
prompts for a financing officer, not a validated credit-risk model.
"""
from dataclasses import dataclass

# --- Rule thresholds (named so they can be shown, explained and changed) ---
AGGRESSIVE_GAP = 0.10        # projected growth > historical average + 10 pp  -> caution
VERY_AGGRESSIVE_GAP = 0.25   # projected growth > historical average + 25 pp  -> high
MARGIN_JUMP = 0.05           # projected margin > best historical margin + 5 pp -> caution
COST_GAP = 0.15              # revenue growth exceeds cost growth by > 15 pp  -> caution
STRESS_GROWTH_HAIRCUT = 0.10  # pessimistic case: historical growth minus 10 pp

RULES = [
    ("Aggressive growth", f"Projected revenue growth is more than {AGGRESSIVE_GAP:.0%} points above the "
                          f"company's historical average growth (high if more than {VERY_AGGRESSIVE_GAP:.0%} points)."),
    ("Margin jump", f"Projected net margin is more than {MARGIN_JUMP:.0%} points above the best margin the "
                    "company has ever reported."),
    ("Costs lag sales", f"Revenue is projected to grow more than {COST_GAP:.0%} points faster than costs."),
    ("Arithmetic", "Projected net profit is higher than projected revenue minus expenses."),
    ("Short history", "Fewer than 2 years of actual figures: growth cannot be benchmarked."),
]

SCENARIO_INFO = {
    "optimistic": ("Optimistic — company projection",
                   "The figures the company submitted, unchanged."),
    "base": ("Base — historical trend",
             "Revenue grows at the company's own historical average rate; net margin equals its historical average."),
    "pessimistic": ("Pessimistic — stress",
                    f"Revenue growth {STRESS_GROWTH_HAIRCUT:.0%} points below the historical average; "
                    "net margin equals the company's worst historical year."),
}


@dataclass(frozen=True)
class Flag:
    code: str
    severity: str        # "info" | "caution" | "high"
    year: int | None
    message: str


def _costs(s: dict):
    """Total costs of an actual statement (COGS + operating), or None if neither reported."""
    if s.get("cogs") is None and s.get("operating_expenses") is None:
        return None
    return (s.get("cogs") or 0) + (s.get("operating_expenses") or 0)


def historical_baseline(statements: list[dict]) -> dict | None:
    """Summary of actual performance used as the benchmark. None if no statements."""
    if not statements:
        return None
    ordered = sorted(statements, key=lambda s: s["year"])
    first, last = ordered[0], ordered[-1]
    span = last["year"] - first["year"]

    cagr, cagr_note = None, ""
    if span < 1:
        cagr_note = "Only 1 year of actual figures"
    elif first["revenue"] <= 0 or last["revenue"] <= 0:
        cagr_note = "Revenue is zero in the first or last year"
    else:
        cagr = (last["revenue"] / first["revenue"]) ** (1 / span) - 1

    margins = [s["net_profit"] / s["revenue"] for s in ordered if s["revenue"] > 0]
    return {
        "first_year": first["year"],
        "last_year": last["year"],
        "last_revenue": last["revenue"],
        "last_costs": _costs(last),
        "cagr": cagr,
        "cagr_note": cagr_note,
        "avg_margin": sum(margins) / len(margins) if margins else None,
        "min_margin": min(margins) if margins else None,
        "max_margin": max(margins) if margins else None,
    }


def assess_projections(statements: list[dict], projections: list[dict]) -> list[Flag]:
    """Rule-based checks of each projected year against history and the previous year."""
    flags: list[Flag] = []
    if not projections:
        return flags
    base = historical_baseline(statements)
    if base is None:
        return [Flag("NO_HISTORY", "high", None,
                     "No actual financial statements: projections cannot be compared with anything.")]
    if base["cagr"] is None:
        flags.append(Flag("SHORT_HISTORY", "info", None,
                          f"Growth cannot be benchmarked: {base['cagr_note'].lower()}."))

    prev_year, prev_rev, prev_costs = base["last_year"], base["last_revenue"], base["last_costs"]
    for p in sorted(projections, key=lambda x: x["year"]):
        y, rev, exp, np_ = p["year"], p["revenue"], p.get("expenses"), p["net_profit"]

        if exp is not None and np_ > rev - exp:
            flags.append(Flag("ARITHMETIC", "caution", y,
                              f"{y}: net profit ({np_:,.0f}) is higher than revenue minus expenses "
                              f"({rev - exp:,.0f}). Check the figures.".replace(",", ".")))

        growth = (rev - prev_rev) / prev_rev if prev_rev and prev_rev > 0 else None
        if y != prev_year + 1:
            flags.append(Flag("GAP_YEAR", "info", y, f"{y}: year {prev_year + 1} is missing, growth is over more than one year."))
            growth = None

        if growth is not None and base["cagr"] is not None:
            gap = growth - base["cagr"]
            if gap > AGGRESSIVE_GAP:
                severity = "high" if gap > VERY_AGGRESSIVE_GAP else "caution"
                flags.append(Flag("AGGRESSIVE_GROWTH", severity, y,
                                  f"{y}: revenue growth of {growth:.0%} versus a historical average of "
                                  f"{base['cagr']:.0%} per year ({gap * 100:+.0f} percentage points)."))

        if rev > 0 and base["max_margin"] is not None:
            margin = np_ / rev
            if margin > base["max_margin"] + MARGIN_JUMP:
                flags.append(Flag("MARGIN_JUMP", "caution", y,
                                  f"{y}: net margin of {margin:.1%} versus a best historical margin of "
                                  f"{base['max_margin']:.1%}."))

        if growth is not None and exp is not None and prev_costs:
            cost_growth = (exp - prev_costs) / prev_costs
            if growth - cost_growth > COST_GAP:
                flags.append(Flag("COSTS_LAG", "caution", y,
                                  f"{y}: revenue grows {growth:.0%} but costs only {cost_growth:.0%}. "
                                  "Ask what makes the extra sales so cheap to produce."))

        prev_year, prev_rev, prev_costs = y, rev, exp
    return flags


def build_scenarios(statements: list[dict], projections: list[dict]) -> dict:
    """Revenue and net profit per projected year under three scenarios.

    Returns {"optimistic": [{"year", "revenue", "net_profit"}], "base": [...], "pessimistic": [...]}.
    Base and pessimistic are omitted when there is no usable history.
    """
    if not projections:
        return {}
    ordered = sorted(projections, key=lambda x: x["year"])
    result = {"optimistic": [{"year": p["year"], "revenue": p["revenue"], "net_profit": p["net_profit"]}
                             for p in ordered]}
    base = historical_baseline(statements)
    if base is None or base["avg_margin"] is None:
        return result

    growth = base["cagr"] if base["cagr"] is not None else 0.0
    for name, g, margin in [
        ("base", growth, base["avg_margin"]),
        ("pessimistic", growth - STRESS_GROWTH_HAIRCUT, base["min_margin"]),
    ]:
        rows = []
        for p in ordered:
            years_ahead = p["year"] - base["last_year"]
            revenue = base["last_revenue"] * (1 + g) ** years_ahead
            rows.append({"year": p["year"], "revenue": revenue, "net_profit": revenue * margin})
        result[name] = rows
    return result


def bank_profit_share(net_profit: float, nisbah_pct: float | None) -> float | None:
    """Musyarakah / Mudharabah: the bank's share of profit for a year (no share of a loss is paid out).
    Simplification: applies the nisbah to the whole company's profit, not a ring-fenced project."""
    if nisbah_pct is None:
        return None
    return max(net_profit, 0) * nisbah_pct / 100
