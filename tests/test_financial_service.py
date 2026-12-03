"""Day 2 tests: ratio calculations and edge cases. Run:  python -m pytest -v"""
import pytest

from services import financial_service as fs


def stmt(**kw):
    base = dict(year=2025, revenue=1_000, cogs=600, operating_expenses=200, net_profit=100,
                current_assets=300, current_liabilities=150, total_assets=1_000,
                total_liabilities=400, equity=600)
    base.update(kw)
    return base


# --- Normal calculations ---

def test_current_ratio():
    assert fs.current_ratio(stmt()).value == pytest.approx(2.0)


def test_net_profit_margin():
    assert fs.net_profit_margin(stmt()).value == pytest.approx(0.10)


def test_debt_to_equity():
    assert fs.debt_to_equity(stmt()).value == pytest.approx(400 / 600)


def test_roa():
    assert fs.roa(stmt()).value == pytest.approx(0.10)


def test_revenue_growth():
    prev, cur = stmt(year=2024, revenue=800), stmt(year=2025, revenue=1_000)
    assert fs.revenue_growth(cur, prev).value == pytest.approx(0.25)


def test_negative_growth_is_calculated():
    prev, cur = stmt(year=2024, revenue=1_000), stmt(year=2025, revenue=900)
    assert fs.revenue_growth(cur, prev).value == pytest.approx(-0.10)


# --- Edge cases: never crash, never show a misleading number ---

def test_zero_current_liabilities():
    r = fs.current_ratio(stmt(current_liabilities=0))
    assert r.value is None and "zero" in r.note


def test_missing_data():
    r = fs.current_ratio(stmt(current_assets=None))
    assert r.value is None and "Missing" in r.note


def test_zero_revenue_margin():
    assert fs.net_profit_margin(stmt(revenue=0)).value is None


def test_negative_equity():
    r = fs.debt_to_equity(stmt(equity=-50))
    assert r.value is None and "Negative equity" in r.note


def test_loss_gives_negative_margin():
    assert fs.net_profit_margin(stmt(net_profit=-50)).value == pytest.approx(-0.05)


def test_growth_needs_previous_year():
    assert fs.revenue_growth(stmt(), None).value is None


def test_growth_with_gap_year():
    r = fs.revenue_growth(stmt(year=2025), stmt(year=2023))
    assert r.value is None and "2024" in r.note


def test_growth_previous_revenue_zero():
    assert fs.revenue_growth(stmt(year=2025), stmt(year=2024, revenue=0)).value is None


def test_calculate_metrics_sorts_years():
    rows = fs.calculate_metrics([stmt(year=2025, revenue=1_200), stmt(year=2024, revenue=1_000)])
    assert [r["year"] for r in rows] == [2024, 2025]
    assert rows[0]["metrics"]["revenue_growth"].value is None
    assert rows[1]["metrics"]["revenue_growth"].value == pytest.approx(0.20)


def test_history_status():
    assert "No financial" in fs.history_status([])
    assert "Only 1 year" in fs.history_status([stmt()])


def test_balance_check():
    assert fs.balance_check(stmt()) is None
    assert fs.balance_check(stmt(equity=100)) is not None


# --- Repayment capacity ---

def test_murabahah_obligation():
    # 120M, 12 months, 10% flat -> 132M total -> 132M per year
    r = fs.annual_obligation(120_000_000, 12, "Murabahah", 10.0)
    assert r.value == pytest.approx(132_000_000)


def test_musyarakah_obligation_is_capital_only():
    r = fs.annual_obligation(120_000_000, 24, "Musyarakah", None)
    assert r.value == pytest.approx(60_000_000)


def test_coverage():
    ob = fs.annual_obligation(120_000_000, 12, "Murabahah", 10.0)
    assert fs.repayment_coverage(264_000_000, ob).value == pytest.approx(2.0)


def test_coverage_with_loss():
    ob = fs.annual_obligation(120_000_000, 12, "Murabahah", 10.0)
    r = fs.repayment_coverage(-10, ob)
    assert r.value is None and "loss" in r.note


def test_coverage_for_profit_sharing_subtracts_bank_share():
    ob = fs.annual_obligation(120_000_000, 24, "Musyarakah", None)          # 60M capital return per year
    assert fs.coverage_for(100_000_000, ob, "Musyarakah", 40).value == pytest.approx(1.0)   # (100-40)/60
    assert fs.coverage_for(100_000_000, ob, "Musyarakah", None).value == pytest.approx(100 / 60)


def test_coverage_for_asset_based_unchanged():
    ob = fs.annual_obligation(120_000_000, 12, "Murabahah", 10.0)
    assert fs.coverage_for(264_000_000, ob, "Murabahah", 35).value == pytest.approx(2.0)
