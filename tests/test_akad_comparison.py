"""Contract comparison: the same application under all four contracts."""
import pytest

from database.connection import init_db
from seed_demo_data import seed
from services import akad_comparison as ac
from services import projection_service as ps
from services import review_service as rv
from services import statement_service as ss


@pytest.fixture
def demo(tmp_path):
    db = tmp_path / "t.db"
    init_db(db)
    seed(db)

    def load(prefix):
        a = [x for x in rv.list_applications_with_company(db) if x["company_name"].startswith(prefix)][0]
        company = {"name": a["company_name"], "business_description": a["business_description"]}
        return company, a, ss.list_statements(a["company_id"], db), ps.list_projections(a["company_id"], db)
    return load


def test_fixed_vs_capital_obligation(demo):
    company, a, st_, pr = demo("UD Tani")                     # Rp 600M, 48 months
    r = ac.compare(company, a, st_, pr, margin_pct=11.0, nisbah_pct=30.0)
    assert r["contracts"]["Ijarah"]["obligation"].value == pytest.approx(216_000_000)      # 600M*(1+11%*4)/4
    assert r["contracts"]["Musyarakah"]["obligation"].value == pytest.approx(150_000_000)  # 600M/4


def test_fixed_return_does_not_move_but_profit_share_does(demo):
    r = ac.compare(*demo("UD Tani"), margin_pct=11.0, nisbah_pct=30.0)
    assert ac.bank_return_spread(r["contracts"]["Murabahah"]) == 0
    assert ac.bank_return_spread(r["contracts"]["Musyarakah"]) > 0
    opt = r["contracts"]["Musyarakah"]["scenarios"]["optimistic"]
    assert opt["bank_return"] == pytest.approx(0.30 * 300_000_000)                        # 30% of Rp 300M


def test_profit_sharing_coverage_is_after_bank_share(demo):
    r = ac.compare(*demo("UD Tani"), margin_pct=11.0, nisbah_pct=30.0)
    opt = r["contracts"]["Musyarakah"]["scenarios"]["optimistic"]
    assert opt["coverage"].value == pytest.approx((300_000_000 - 90_000_000) / 150_000_000)  # 1.4x, not 2.0x
    assert (opt["surplus"] < 0) == (opt["coverage"].value < 1)


def test_fit_flags(demo):
    r = ac.compare(*demo("PT Sinar"), margin_pct=10.0, nisbah_pct=35.0)    # working-capital purpose, no asset
    murabahah = {f.key for f in r["contracts"]["Murabahah"]["fit"]}
    assert {"CMP_NO_ASSET", "SHR_MURABAHAH_PURPOSE"} <= murabahah
    assert r["contracts"]["Musyarakah"]["fit"] == []
    tani = ac.compare(*demo("UD Tani"), margin_pct=11.0, nisbah_pct=30.0)
    assert "CMP_LEASE_WORDING" in {f.key for f in tani["contracts"]["Murabahah"]["fit"]}
    assert tani["contracts"]["Ijarah"]["fit"] == []


def test_without_projections_uses_latest_actual(demo):
    company, a, st_, _ = demo("CV Berkah")
    r = ac.compare(company, a, st_, [], margin_pct=10.0, nisbah_pct=30.0)
    assert list(r["scenarios"]) == ["actual"] and r["scenarios"]["actual"][0] == 2025
