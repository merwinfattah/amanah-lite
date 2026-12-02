"""Day 3 tests: charts build without errors, including with missing data."""
import charts


STATEMENTS = [
    dict(year=2024, revenue=1_000_000_000, cogs=600_000_000, operating_expenses=200_000_000,
         net_profit=100_000_000, current_assets=300, current_liabilities=150,
         total_assets=1_000, total_liabilities=400, equity=600),
    dict(year=2025, revenue=1_200_000_000, cogs=None, operating_expenses=None,
         net_profit=-50_000_000, current_assets=None, current_liabilities=None,
         total_assets=None, total_liabilities=None, equity=None),
]


def test_bar_chart_has_three_series_and_handles_missing_costs():
    fig = charts.revenue_cost_profit_chart(STATEMENTS)
    assert len(fig.data) == 3
    assert fig.data[1].y[1] is None          # costs not reported in 2025 -> gap, not zero
    assert fig.data[2].y[1] == -50           # loss shown as negative, in IDR million


def test_ratio_chart_leaves_gap_for_missing_year():
    fig = charts.ratio_trend_chart(STATEMENTS, "current_ratio", "dark", 1.0, "1.0x")
    assert list(fig.data[0].y) == [2.0, None]
