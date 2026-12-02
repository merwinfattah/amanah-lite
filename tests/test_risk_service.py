"""Day 5 tests: risk flags, contract checks and the review audit trail."""
import pytest

from database.connection import init_db
from seed_demo_data import seed
from services import review_service as rv
from services import risk_service as rs
from services import statement_service as ss
from services import projection_service as ps


def stmt(year, revenue=1000, net_profit=100, ca=300, cl=150, ta=1000, tl=400, eq=600):
    return dict(year=year, revenue=revenue, net_profit=net_profit, cogs=600, operating_expenses=300,
                current_assets=ca, current_liabilities=cl, total_assets=ta, total_liabilities=tl, equity=eq)


HEALTHY = [stmt(2023), stmt(2024), stmt(2025)]
COMPANY = {"name": "Test Co", "business_description": "Retail shop"}


def app(**kw):
    a = dict(id=1, akad="Murabahah", requested_amount=50, tenor_months=12, expected_margin_pct=10.0,
             bank_nisbah_pct=None, purpose="Buy a delivery van")
    a.update(kw)
    return a


def keys(flags):
    return {f.key for f in flags}


def test_healthy_company_has_no_flags():
    assert rs.build_risk_flags(COMPANY, app(), HEALTHY, []) == []


def test_no_statements():
    assert "DQ_NO_STATEMENTS" in keys(rs.build_risk_flags(COMPANY, app(), [], []))


def test_current_ratio_below_one_is_high():
    flags = rs.build_risk_flags(COMPANY, app(), HEALTHY[:2] + [stmt(2025, ca=100, cl=150)], [])
    f = [f for f in flags if f.key == "LIQ_BELOW_ONE"][0]
    assert f.severity == "high" and "0.67x" in f.evidence


def test_declining_margin():
    s = [stmt(2023, net_profit=100), stmt(2024, net_profit=80), stmt(2025, net_profit=60)]
    assert "PRF_DECLINING" in keys(rs.build_risk_flags(COMPANY, app(), s, []))


def test_loss_is_high():
    assert "PRF_LOSS" in keys(rs.build_risk_flags(COMPANY, app(), HEALTHY[:2] + [stmt(2025, net_profit=-5)], []))


def test_negative_equity():
    s = HEALTHY[:2] + [stmt(2025, ta=1000, tl=1100, eq=-100)]
    assert "LEV_NEGATIVE_EQUITY" in keys(rs.build_risk_flags(COMPANY, app(), s, []))


def test_coverage_below_one():
    # obligation = 1200 * 1.1 = 1320/yr vs profit 100
    flags = rs.build_risk_flags(COMPANY, app(requested_amount=1200), HEALTHY, [])
    assert "REP_BELOW_ONE" in keys(flags)
    assert "LEV_AMOUNT_VS_EQUITY" in keys(flags)   # 1200 > equity 600


def test_murabahah_working_capital_purpose():
    flags = rs.build_risk_flags(COMPANY, app(purpose="Modal kerja untuk gaji karyawan"), HEALTHY, [])
    assert "SHR_MURABAHAH_PURPOSE" in keys(flags)


def test_activity_screening():
    flags = rs.build_risk_flags({"name": "X", "business_description": "Restaurant serving beer"}, app(), HEALTHY, [])
    f = [f for f in flags if f.key == "SHR_ACTIVITY_SCREENING"][0]
    assert "qualified Shariah personnel" in f.rule


def test_profit_sharing_without_projections():
    flags = rs.build_risk_flags(COMPANY, app(akad="Musyarakah", bank_nisbah_pct=30, expected_margin_pct=None),
                                HEALTHY, [])
    assert "SHR_NO_PROJECTIONS" in keys(flags)


def test_mudharabah_loss_note():
    flags = rs.build_risk_flags(COMPANY, app(akad="Mudharabah", bank_nisbah_pct=30, expected_margin_pct=None),
                                HEALTHY, [dict(year=2026, revenue=1100, net_profit=110, expenses=None)])
    assert "SHR_MUDHARABAH_LOSS" in keys(flags)


def test_flag_keys_are_unique():
    db_flags = rs.build_risk_flags(COMPANY, app(requested_amount=1200, purpose="working capital"),
                                   [stmt(2025, ca=100, cl=150, net_profit=-5)], [])
    assert len(keys(db_flags)) == len(db_flags)


# --- Reviews / audit trail ---

@pytest.fixture
def db(tmp_path):
    path = tmp_path / "t.db"
    init_db(path)
    seed(path)
    return path


def test_review_requires_reason_and_name():
    assert rv.validate_review("Dismissed", "ok", "Officer")
    assert rv.validate_review("Dismissed", "Verified with the buyer contract", "")
    assert rv.validate_review("Accepted", "Verified with the buyer contract", "Officer") == []


def test_reviews_are_append_only(db):
    a = rv.list_applications_with_company(db)[1]                 # PT Sinar Halal Foods
    flags = rs.build_risk_flags({"name": a["company_name"], "business_description": a["business_description"]},
                                a, ss.list_statements(a["company_id"], db), ps.list_projections(a["company_id"], db))
    f = flags[0]
    rv.save_review(a["id"], f, "Needs follow-up", "Ask for the signed contract", "Officer A", db)
    rv.save_review(a["id"], f, "Accepted", "Signed contract received and checked", "Officer A", db)
    assert rv.latest_reviews(a["id"], db)[f.key]["decision"] == "Accepted"
    assert len(rv.review_history(a["id"], db)) == 2               # history kept


def test_demo_companies_differ(db):
    counts = {}
    for a in rv.list_applications_with_company(db):
        flags = rs.build_risk_flags({"name": a["company_name"], "business_description": a["business_description"]},
                                    a, ss.list_statements(a["company_id"], db), ps.list_projections(a["company_id"], db))
        counts[a["company_name"]] = rs.severity_counts(flags)["high"]
    assert counts["CV Berkah Logistik (fictional)"] == 0
    assert counts["PT Sinar Halal Foods (fictional)"] >= 3
