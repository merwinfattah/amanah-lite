"""Day 4 tests: projection rules, scenarios and saving. Run:  python -m pytest -v"""
import pytest

from database.connection import init_db
from seed_demo_data import seed
from services import projection_analysis as pa
from services import projection_service as ps
from services import statement_service as ss


def actual(year, revenue, net_profit, cogs=None, opex=None):
    return dict(year=year, revenue=revenue, net_profit=net_profit, cogs=cogs, operating_expenses=opex)


# History: revenue 1000 -> 1210 over 2 years = 10% per year; margins 10%, 10%, 10%
HISTORY = [actual(2023, 1000, 100, 600, 300), actual(2024, 1100, 110, 660, 330), actual(2025, 1210, 121, 726, 363)]


def proj(year, revenue, net_profit, expenses=None):
    return dict(year=year, revenue=revenue, net_profit=net_profit, expenses=expenses)


def codes(flags):
    return {f.code for f in flags}


# --- Baseline ---

def test_baseline_cagr_and_margins():
    b = pa.historical_baseline(HISTORY)
    assert b["cagr"] == pytest.approx(0.10)
    assert b["avg_margin"] == pytest.approx(0.10)
    assert b["last_costs"] == 726 + 363


def test_baseline_single_year():
    b = pa.historical_baseline([actual(2025, 1000, 100)])
    assert b["cagr"] is None and "1 year" in b["cagr_note"]


# --- Rules ---

def test_realistic_projection_has_no_flags():
    assert pa.assess_projections(HISTORY, [proj(2026, 1331, 133, 1198)]) == []


def test_aggressive_growth_caution():
    flags = pa.assess_projections(HISTORY, [proj(2026, 1210 * 1.25, 150)])   # +25% vs 10%
    f = [f for f in flags if f.code == "AGGRESSIVE_GROWTH"][0]
    assert f.severity == "caution"


def test_very_aggressive_growth_high():
    flags = pa.assess_projections(HISTORY, [proj(2026, 1210 * 2, 240)])      # +100%
    assert [f for f in flags if f.code == "AGGRESSIVE_GROWTH"][0].severity == "high"


def test_margin_jump():
    assert "MARGIN_JUMP" in codes(pa.assess_projections(HISTORY, [proj(2026, 1331, 250)]))  # 18.8% vs 10%


def test_costs_lag():
    # revenue +30%, costs flat
    assert "COSTS_LAG" in codes(pa.assess_projections(HISTORY, [proj(2026, 1573, 150, 1089)]))


def test_arithmetic_check():
    assert "ARITHMETIC" in codes(pa.assess_projections(HISTORY, [proj(2026, 1331, 500, 1200)]))


def test_short_history_note():
    flags = pa.assess_projections([actual(2025, 1000, 100)], [proj(2026, 3000, 300)])
    assert "SHORT_HISTORY" in codes(flags) and "AGGRESSIVE_GROWTH" not in codes(flags)


def test_no_history():
    assert codes(pa.assess_projections([], [proj(2026, 1000, 100)])) == {"NO_HISTORY"}


def test_gap_year_skips_growth_check():
    flags = pa.assess_projections(HISTORY, [proj(2027, 5000, 400)])
    assert "GAP_YEAR" in codes(flags) and "AGGRESSIVE_GROWTH" not in codes(flags)


def test_second_year_compared_with_first_projected_year():
    flags = pa.assess_projections(HISTORY, [proj(2026, 1331, 133), proj(2027, 2662, 266)])  # 2027: +100%
    assert [f.year for f in flags if f.code == "AGGRESSIVE_GROWTH"] == [2027]


# --- Scenarios ---

def test_scenarios():
    sc = pa.build_scenarios(HISTORY, [proj(2026, 2000, 300), proj(2027, 2500, 400)])
    assert sc["optimistic"][0]["revenue"] == 2000
    assert sc["base"][0]["revenue"] == pytest.approx(1331)            # 1210 * 1.10
    assert sc["base"][1]["revenue"] == pytest.approx(1464.1)          # 1210 * 1.10^2
    assert sc["base"][0]["net_profit"] == pytest.approx(133.1)        # 10% margin
    assert sc["pessimistic"][0]["revenue"] == pytest.approx(1210)     # growth 10% - 10 pp = 0%


def test_scenarios_without_history_only_optimistic():
    assert list(pa.build_scenarios([], [proj(2026, 1000, 100)])) == ["optimistic"]


def test_bank_profit_share():
    assert pa.bank_profit_share(1000, 35) == pytest.approx(350)
    assert pa.bank_profit_share(-500, 35) == 0
    assert pa.bank_profit_share(1000, None) is None


# --- Saving ---

def test_projection_year_must_follow_actuals():
    assert ps.validate_projection(proj(2025, 1000, 100), last_actual_year=2025)
    assert ps.validate_projection(proj(2026, 1000, 100), last_actual_year=2025) == []


def test_seeded_demo_projections(tmp_path):
    db = tmp_path / "t.db"
    init_db(db)
    seed(db)
    companies = {c["name"]: c["id"] for c in ss.list_companies(db_path=db)}
    berkah = companies["CV Berkah Logistik (fictional)"]
    tani = companies["UD Tani Makmur (fictional)"]
    # The healthy company should raise no flags; the aggressive one several.
    assert pa.assess_projections(ss.list_statements(berkah, db), ps.list_projections(berkah, db)) == []
    tani_flags = pa.assess_projections(ss.list_statements(tani, db), ps.list_projections(tani, db))
    assert {"AGGRESSIVE_GROWTH", "MARGIN_JUMP", "COSTS_LAG"} <= codes(tani_flags)
