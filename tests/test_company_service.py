"""Day 1 tests: validation rules and saving/reading from SQLite.
Run from the project root with:  python -m pytest -v
"""
import pytest

from database.connection import init_db
from services import company_service as cs


def valid_data(**overrides):
    data = {
        "company_name": "CV Berkah Logistik",
        "industry": "Transportation & Logistics",
        "year_established": 2017,
        "business_description": "Regional delivery service (fictional).",
        "requested_amount": 450_000_000,
        "akad": "Murabahah",
        "purpose": "Buy a delivery truck",
        "asset_description": "1 unit box truck",
        "tenor_months": 36,
        "expected_margin_pct": 10.0,
        "bank_nisbah_pct": None,
    }
    data.update(overrides)
    return data


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.db"
    init_db(path)
    return path


def test_valid_application_has_no_errors():
    assert cs.validate_application(valid_data()) == []


def test_missing_company_name():
    assert any("Company name" in e for e in cs.validate_application(valid_data(company_name="  ")))


def test_zero_amount_rejected():
    assert any("amount" in e for e in cs.validate_application(valid_data(requested_amount=0)))


def test_murabahah_requires_asset():
    errors = cs.validate_application(valid_data(asset_description=""))
    assert any("asset" in e for e in errors)


def test_musyarakah_requires_nisbah():
    errors = cs.validate_application(valid_data(akad="Musyarakah", bank_nisbah_pct=None))
    assert any("nisbah" in e for e in errors)


def test_save_and_list(db):
    app_id = cs.create_application(valid_data(), db_path=db)
    df = cs.list_applications(db_path=db)
    assert len(df) == 1
    assert df.iloc[0]["application_id"] == app_id
    assert df.iloc[0]["requested_amount"] == 450_000_000


def test_only_relevant_pricing_field_is_stored(db):
    cs.create_application(
        valid_data(akad="Musyarakah", bank_nisbah_pct=35.0, expected_margin_pct=10.0), db_path=db
    )
    row = cs.list_applications(db_path=db).iloc[0]
    assert row["bank_nisbah_pct"] == 35.0
    assert row["expected_margin_pct"] is None or row["expected_margin_pct"] != row["expected_margin_pct"]  # None/NaN


def test_invalid_data_is_not_saved(db):
    with pytest.raises(ValueError):
        cs.create_application(valid_data(company_name=""), db_path=db)
    assert cs.list_applications(db_path=db).empty


def test_format_idr():
    assert cs.format_idr(12_500_000) == "Rp 12.500.000"


def test_format_idr_short():
    assert cs.format_idr_short(2_600_000_000) == "Rp 2,60 M"
    assert cs.format_idr_short(450_000_000) == "Rp 450 jt"
    assert cs.format_idr_short(-10_000_000) == "-Rp 10 jt"
