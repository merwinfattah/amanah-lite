"""Day 2 tests: saving statements and demo data."""
import pytest

from database.connection import init_db
from seed_demo_data import seed
from services import statement_service as ss
from services.company_service import create_application
from tests.test_company_service import valid_data


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.db"
    init_db(path)
    return path


def company(db):
    create_application(valid_data(), db_path=db)
    return ss.list_companies(db_path=db)[0]["id"]


def test_save_and_update_same_year(db):
    cid = company(db)
    ss.save_statement(cid, {"year": 2024, "revenue": 100, "net_profit": 10}, db_path=db)
    ss.save_statement(cid, {"year": 2024, "revenue": 200, "net_profit": 20}, db_path=db)
    rows = ss.list_statements(cid, db_path=db)
    assert len(rows) == 1 and rows[0]["revenue"] == 200


def test_validation():
    assert ss.validate_statement({"year": 2024, "revenue": 100, "net_profit": -5}) == []
    assert ss.validate_statement({"year": 2024, "revenue": -1, "net_profit": 0})
    assert ss.validate_statement({"year": 2024, "revenue": 1, "net_profit": 0,
                                  "current_assets": 10, "total_assets": 5})


def test_seed_runs_once(db):
    assert seed(db) is True
    assert seed(db) is False
    assert len(ss.list_companies(db_path=db)) == 3
