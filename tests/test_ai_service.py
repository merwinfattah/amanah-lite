"""Day 6 tests: facts sheet, post-checks, structured call (with a fake client), logging.
No real API call is made, so these tests are free and work offline."""
from types import SimpleNamespace

import pytest

from database.connection import init_db
from seed_demo_data import seed
from services import ai_service as ai
from services import projection_service as ps
from services import review_service as rv
from services import risk_service as rs
from services import statement_service as ss


@pytest.fixture
def case(tmp_path):
    """Demo company UD Tani Makmur with everything the AI section needs."""
    db = tmp_path / "t.db"
    init_db(db)
    seed(db)
    a = [x for x in rv.list_applications_with_company(db) if x["company_name"].startswith("UD Tani")][0]
    company = {"name": a["company_name"], "business_description": a["business_description"], "industry": a["industry"]}
    statements, projections = ss.list_statements(a["company_id"], db), ps.list_projections(a["company_id"], db)
    flags = rs.build_risk_flags(company, a, statements, projections)
    facts = ai.build_facts_sheet(company, a, statements, projections, flags)
    return SimpleNamespace(db=db, app=a, company=company, flags=flags, facts=facts)


def analysis(**kw):
    base = dict(facts=["Coverage is 0.32x on 2025 profit."], assumptions=["Revenue reaches Rp 1.500.000.000."],
                uncertainties=["Buyer demand is not evidenced."],
                questions=[{"flag_key": "REP_BELOW_ONE", "question": "How will payments be made?"}],
                inconsistencies=[])
    base.update(kw)
    return ai.Analysis.model_validate(base)


def test_facts_sheet_contains_calculated_figures_and_flags(case):
    assert "Repayment coverage on 2025 profit: 0.32x" in case.facts
    assert "REP_BELOW_ONE" in case.facts
    assert "Rp 216.000.000" in case.facts


def test_clean_output_passes_all_checks(case):
    assert ai.run_checks(analysis(), case.facts, case.flags, case.company["name"]) == {
        "unverified_numbers": [], "forbidden_language": [], "unknown_flag_keys": []}


def test_invented_number_is_caught(case):
    a = analysis(facts=["Coverage is 0.95x on 2025 profit."])
    assert "0.95" in ai.check_numbers(a, case.facts)


def test_small_counts_are_ignored(case):
    assert ai.check_numbers(analysis(facts=["Only 2 years and 3 buyers."]), case.facts) == []


def test_decision_language_is_caught(case):
    a = analysis(uncertainties=["We recommend to approve this financing."])
    assert "approve" in ai.check_language(a)


def test_company_name_does_not_trigger_language_check():
    a = analysis(facts=["PT Sinar Halal Foods has thin margins."])
    assert ai.check_language(a, "PT Sinar Halal Foods") == []


def test_unknown_flag_key_is_caught(case):
    a = analysis(questions=[{"flag_key": "MADE_UP", "question": "?"},
                            {"flag_key": "GENERAL", "question": "?"}])
    assert ai.check_flag_keys(a, case.flags) == ["MADE_UP"]


def test_generate_with_fake_gemini_client(case):
    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(parsed=analysis(), text=None)

    result = ai.generate_analysis(case.facts, "fake-key", "English", provider="gemini",
                                  client=SimpleNamespace(models=FakeModels()))
    assert result.facts == analysis().facts
    assert captured["config"].response_schema is ai.Analysis      # structured output enforced
    assert case.facts in captured["contents"]


def test_gemini_text_fallback(case):
    class FakeModels:
        def generate_content(self, **kw):
            return SimpleNamespace(parsed=None, text=analysis().model_dump_json())
    result = ai.generate_analysis(case.facts, "k", provider="gemini", client=SimpleNamespace(models=FakeModels()))
    assert result.questions[0].flag_key == "REP_BELOW_ONE"


def test_provider_selection(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    assert ai.get_provider({"gemini": "g", "openai": None}) == "gemini"
    assert ai.get_provider({"gemini": None, "openai": "o"}) == "openai"
    assert ai.get_provider({"gemini": None, "openai": None}) is None
    monkeypatch.setenv("AI_PROVIDER", "openai")
    assert ai.get_provider({"gemini": "g", "openai": "o"}) == "openai"


def test_generate_with_fake_openai_client(case):
    captured = {}

    class FakeResponses:
        def parse(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(output_parsed=analysis())

    result = ai.generate_analysis(case.facts, "fake-key", "Bahasa Indonesia", provider="openai",
                                  client=SimpleNamespace(responses=FakeResponses()))
    assert result.questions[0].flag_key == "REP_BELOW_ONE"
    assert captured["text_format"] is ai.Analysis           # structured output enforced
    assert "Bahasa Indonesia" in captured["instructions"]
    assert case.facts in captured["input"]


def test_invalid_model_answer_raises(case):
    class Bad:
        def parse(self, **kw):
            return SimpleNamespace(output_parsed=None)
    with pytest.raises(RuntimeError):
        ai.generate_analysis(case.facts, "k", provider="openai", client=SimpleNamespace(responses=Bad()))


def test_log_and_read_back(case):
    ai.log_call(case.app["id"], "live", "test-model", "English", case.facts, None, None, error="timeout", db_path=case.db)
    assert ai.latest_log(case.app["id"], case.db) is None       # failed calls are logged but not shown
    ai.log_call(case.app["id"], "live", "test-model", "English", case.facts, analysis(), {"unverified_numbers": []},
                db_path=case.db)
    log = ai.latest_log(case.app["id"], case.db)
    assert log["analysis"].facts == analysis().facts and log["model"] == "test-model"


def test_saved_examples_pass_checks(case):
    """The shipped demo examples must themselves pass the checks."""
    loaded = ai.load_example(case.company["name"])
    assert loaded is not None
    assert not any(ai.run_checks(loaded[0], case.facts, case.flags, case.company["name"]).values())


def test_save_example_roundtrip(tmp_path):
    path = tmp_path / "ex.json"
    ai.save_example("X", "English", analysis(), "test", path)
    import json
    assert json.loads(path.read_text())["companies"]["X"]["English"]["facts"] == analysis().facts
