"""Day 8: open every page of the real app for every demo company and check nothing crashes.
Uses a temporary database (AMANAH_DB_PATH) so your own data/amanah.db is never touched."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from services import akad_service as ak

# url paths used by st.navigation in app.py
PAGES = ["dashboard", "new-application", "applications", "financial-statements",
         "projections", "risk-review", "contract-guide"]


@pytest.fixture
def app_env(tmp_path, monkeypatch):
    monkeypatch.setenv("AMANAH_DB_PATH", str(tmp_path / "smoke.db"))
    # Set the keys to empty strings instead of deleting them: load_dotenv() never overrides a
    # variable that already exists, so your real .env key can't leak into the test.
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    return tmp_path


def open_app(page="dashboard", monkeypatch=None):
    if monkeypatch is not None:
        monkeypatch.setenv("AMANAH_START_PAGE", page)
    app_file = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(str(app_file), default_timeout=60).run()
    assert not at.exception, at.exception
    return at


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(app_env, monkeypatch, page):
    at = open_app(page, monkeypatch)                 # first run auto-loads the demo data
    # pages with a company/application picker: try every option
    if page in ("dashboard", "financial-statements", "projections", "risk-review", "contract-guide"):
        options = at.selectbox[0].options
        assert len(options) == 3
        for opt in options:
            at.selectbox[0].select(opt).run()
            assert not at.exception, f"{page} / {opt}: {at.exception}"


def test_demo_data_loaded_on_first_visit(app_env, monkeypatch):
    at = open_app("applications", monkeypatch)
    assert at.metric[0].value == "3"


def test_saved_example_shows_in_risk_review(app_env, monkeypatch):
    at = open_app("risk-review", monkeypatch)
    at.selectbox[0].select(at.selectbox[0].options[2]).run()      # UD Tani Makmur
    [b for b in at.button if b.label == "Show saved example"][0].click().run()
    assert not at.exception, at.exception
    assert any("Automatic checks passed" in s.value for s in at.success)


def test_every_akad_has_guide_and_checklist():
    for name in ("Murabahah", "Musyarakah", "Mudharabah", "Ijarah"):
        g = ak.AKAD_GUIDE[name]
        assert g["checklist"] and g["requirements"] and "DSN-MUI" in g["fatwa"]


def test_referral_only_includes_contract_flags():
    from types import SimpleNamespace
    flags = [SimpleNamespace(category="Liquidity", title="x"),
             SimpleNamespace(category="Contract / Shariah review", title="y")]
    ref = ak.shariah_referral({"akad": "Ijarah"}, flags)
    assert [f.title for f in ref["flags"]] == ["y"] and "27/DSN-MUI/III/2002" in ref["fatwa"]


def test_no_bank_name_in_app_text():
    """The prototype must not name a specific bank."""
    root = Path(__file__).resolve().parent.parent
    for path in [root / "app.py", *root.glob("services/*.py"), root / "data" / "ai_examples.json"]:
        text = path.read_text(encoding="utf-8").lower()
        assert "bank syariah indonesia" not in text and "bsi" not in text.split(), path
