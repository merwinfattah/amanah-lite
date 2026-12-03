"""AI-assisted explanation layer.

The AI never calculates and never decides. Python builds a "facts sheet" from
figures that were already calculated and tested; the AI may only rewrite those
facts into language for the financing officer. Afterwards Python checks the
output for numbers that are not in the facts sheet and for decision or
Shariah-compliance language, and logs every call.
"""
import json
import os
import re
from contextlib import closing
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from database.connection import PROJECT_ROOT, get_connection
from services import financial_service as fs
from services import projection_analysis as pa
from services.company_service import PROFIT_SHARING_AKAD, format_idr

# Two interchangeable providers. The facts sheet, checks and logging are identical for both.
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash",   # Google free tier
                  "openai": "gpt-6-luna"}
EXAMPLES_PATH = PROJECT_ROOT / "data" / "ai_examples.json"


# --------------------------------------------------------------------------
# 1. Output structure the AI must return (enforced by structured outputs)
# --------------------------------------------------------------------------
class VisitQuestion(BaseModel):
    flag_key: str = Field(description="Key of the risk flag this question follows up, copied exactly from the facts sheet")
    question: str


class Analysis(BaseModel):
    facts: list[str] = Field(description="What the actual historical figures show. Only figures from the facts sheet.")
    assumptions: list[str] = Field(description="What the company's projections and repayment case depend on.")
    uncertainties: list[str] = Field(description="What cannot be judged from the available data.")
    questions: list[VisitQuestion] = Field(description="3 to 6 specific, verifiable questions for the client visit.")
    inconsistencies: list[str] = Field(description="Contradictions between the company's text and its numbers, or between its statements. Empty if none.")


SYSTEM_PROMPT = """You assist a financing officer at an Islamic bank who is reviewing a business financing application.
You receive a FACTS SHEET prepared by software. All calculations are already done.

Rules:
1. Use only information in the facts sheet. Do not add outside facts about the company, industry or market.
2. Copy every number exactly as written in the facts sheet. Do not round, convert units, or calculate new numbers.
3. Do not recommend approving, rejecting, or any decision on the financing. The officer decides.
4. Do not state or imply that anything is Shariah compliant or non-compliant. Shariah matters are referred to qualified Shariah personnel.
5. Keep facts (historical figures), assumptions (what the projections depend on) and uncertainties (what the data cannot show) strictly separate.
6. Questions must be specific and answerable with evidence (documents, contracts, site observation). Each question must reference one flag key from the facts sheet, or GENERAL if it does not follow up a specific flag.
7. Inconsistencies: only list genuine contradictions you can point to in the facts sheet. If there are none, return an empty list.
8. Be concise: one or two sentences per item."""

LANGUAGE_NOTE = {
    "English": "Write in English.",
    "Bahasa Indonesia": "Write in Bahasa Indonesia (formal banking register). Keep flag keys unchanged.",
}


# --------------------------------------------------------------------------
# 2. Facts sheet: every number the AI may use, formatted once by Python
# --------------------------------------------------------------------------
def _pct(v):
    return "n/a" if v is None else f"{v:.1%}"


def build_facts_sheet(company: dict, application: dict, statements: list[dict],
                      projections: list[dict], flags: list) -> str:
    a = application
    lines = [
        "COMPANY (fictional)",
        f"- Name: {company['name']}",
        f"- Industry: {company.get('industry') or 'n/a'}",
        f"- Business description: {company.get('business_description') or 'n/a'}",
        "",
        "FINANCING APPLICATION",
        f"- Contract (akad): {a['akad']}",
        f"- Requested amount: {format_idr(a['requested_amount'])}",
        f"- Tenor: {a['tenor_months']} months",
        f"- Purpose stated by the company: {a.get('purpose') or 'n/a'}",
        f"- Asset described: {a.get('asset_description') or 'none'}",
    ]
    if a["akad"] in PROFIT_SHARING_AKAD:
        lines.append(f"- Bank profit-sharing ratio (nisbah): {a['bank_nisbah_pct']:.0f}%")
    elif a.get("expected_margin_pct") is not None:
        lines.append(f"- Expected annual margin / ujrah: {a['expected_margin_pct']:.1f}%")

    lines += ["", "ACTUAL FINANCIAL FIGURES"]
    for r, s in zip(fs.calculate_metrics(statements), sorted(statements, key=lambda x: x["year"])):
        m = r["metrics"]
        cr, de, g = m["current_ratio"], m["debt_to_equity"], m["revenue_growth"]
        lines.append(
            f"- {s['year']}: revenue {format_idr(s['revenue'])}; net profit {format_idr(s['net_profit'])}; "
            f"net margin {_pct(m['net_profit_margin'].value)}; "
            f"current ratio {f'{cr.value:.2f}x' if cr.available else 'n/a'}; "
            f"liabilities-to-equity {f'{de.value:.2f}x' if de.available else 'n/a'}; "
            f"revenue growth {_pct(g.value) if g.available else 'n/a'}")
    if not statements:
        lines.append("- None entered.")

    base = pa.historical_baseline(statements)
    if base:
        lines += ["", "HISTORICAL BENCHMARK",
                  f"- Average revenue growth {base['first_year']}-{base['last_year']}: "
                  f"{_pct(base['cagr']) if base['cagr'] is not None else 'n/a (' + base['cagr_note'] + ')'} per year",
                  f"- Net margin range: {_pct(base['min_margin'])} to {_pct(base['max_margin'])}"]

    ob = fs.annual_obligation(a["requested_amount"], a["tenor_months"], a["akad"], a.get("expected_margin_pct"))
    lines += ["", "REPAYMENT"]
    if ob.available:
        lines.append(f"- Estimated annual obligation: {format_idr(ob.value)} ({ob.note})")
        if statements:
            latest = sorted(statements, key=lambda x: x["year"])[-1]
            cov = fs.coverage_for(latest["net_profit"], ob, a["akad"], a.get("bank_nisbah_pct"))
            lines.append(f"- Repayment coverage on {latest['year']} profit: "
                         f"{f'{cov.value:.2f}x' if cov.available else 'n/a (' + cov.note + ')'}")

    if projections:
        lines += ["", "COMPANY PROJECTIONS"]
        for p in sorted(projections, key=lambda x: x["year"]):
            margin = _pct(p["net_profit"] / p["revenue"]) if p["revenue"] else "n/a"
            lines.append(f"- {p['year']}: revenue {format_idr(p['revenue'])}; expenses "
                         f"{format_idr(p['expenses']) if p.get('expenses') is not None else 'n/a'}; net profit "
                         f"{format_idr(p['net_profit'])}; net margin {margin}; "
                         f"company's stated assumption: \"{p.get('assumptions') or 'none given'}\"")
        scenarios = pa.build_scenarios(statements, projections)
        lines += ["", "SCENARIOS (mechanical what-ifs, not forecasts)"]
        for name, rows in scenarios.items():
            label = pa.SCENARIO_INFO[name][0]
            parts = []
            for r in rows:
                part = f"{r['year']} net profit {format_idr(round(r['net_profit']))}"
                if ob.available:
                    cov = fs.coverage_for(r["net_profit"], ob, a["akad"], a.get("bank_nisbah_pct"))
                    part += f", coverage {f'{cov.value:.2f}x' if cov.available else 'n/a'}"
                if a["akad"] in PROFIT_SHARING_AKAD:
                    share = pa.bank_profit_share(r["net_profit"], a["bank_nisbah_pct"])
                    part += f", bank profit share {format_idr(round(share))}"
                parts.append(part)
            lines.append(f"- {label}: " + "; ".join(parts))

    lines += ["", "RISK FLAGS FROM THE RULE ENGINE (key | severity | title | evidence)"]
    for f in flags:
        lines.append(f"- {f.key} | {f.severity} | {f.title} | {f.evidence}")
    if not flags:
        lines.append("- No rule was triggered.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 3. Post-checks: invented numbers and forbidden language
# --------------------------------------------------------------------------
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
FORBIDDEN = [
    "approve", "approval", "reject", "decline the", "should be granted", "should not be granted",
    "recommend financing", "creditworthy", "layak dibiayai", "disetujui", "ditolak", "setujui", "tolak",
    "shariah compliant", "sharia compliant", "shariah-compliant", "non-compliant", "certified halal",
    "sesuai syariah", "tidak sesuai syariah",
]


def _numbers(text: str) -> set[str]:
    return {n.rstrip(".,") for n in NUMBER_RE.findall(text)}


def check_numbers(analysis: Analysis, facts_sheet: str) -> list[str]:
    """Numbers in the AI output that do not appear in the facts sheet.
    Small whole numbers (0-10) are ignored: they are usually counts ("two years")."""
    allowed = _numbers(facts_sheet)
    found = _numbers(" ".join(_all_text(analysis)))
    return sorted(n for n in found - allowed if not (n.isdigit() and int(n) <= 10))


def check_language(analysis: Analysis, company_name: str = "") -> list[str]:
    text = " ".join(_all_text(analysis)).lower()
    if company_name:
        text = text.replace(company_name.lower(), "")
    return [w for w in FORBIDDEN if w in text]


def check_flag_keys(analysis: Analysis, flags: list) -> list[str]:
    valid = {f.key for f in flags} | {"GENERAL"}
    return [q.flag_key for q in analysis.questions if q.flag_key not in valid]


def _all_text(a: Analysis) -> list[str]:
    return a.facts + a.assumptions + a.uncertainties + a.inconsistencies + [q.question for q in a.questions]


def run_checks(analysis: Analysis, facts_sheet: str, flags: list, company_name: str = "") -> dict:
    return {"unverified_numbers": check_numbers(analysis, facts_sheet),
            "forbidden_language": check_language(analysis, company_name),
            "unknown_flag_keys": check_flag_keys(analysis, flags)}


# --------------------------------------------------------------------------
# 4. Calling the model, examples, logging
# --------------------------------------------------------------------------
def get_provider(available_keys: dict) -> str | None:
    """AI_PROVIDER setting wins; otherwise use whichever key exists (Gemini first)."""
    chosen = os.getenv("AI_PROVIDER", "").lower()
    if chosen in DEFAULT_MODELS and available_keys.get(chosen):
        return chosen
    for name in ("gemini", "openai"):
        if available_keys.get(name):
            return name
    return None


def get_model(provider: str = "gemini") -> str:
    env = {"gemini": "GEMINI_MODEL", "openai": "OPENAI_MODEL"}[provider]
    return os.getenv(env) or DEFAULT_MODELS[provider]


def generate_analysis(facts_sheet: str, api_key: str, language: str = "English",
                      provider: str = "gemini", client=None) -> Analysis:
    """One structured-output call to the chosen provider. `client` can be injected for tests."""
    instructions = SYSTEM_PROMPT + "\n" + LANGUAGE_NOTE.get(language, "")
    prompt = "FACTS SHEET\n\n" + facts_sheet
    if provider == "gemini":
        from google.genai import types
        if client is None:
            from google import genai
            client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=get_model("gemini"),
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=instructions,
                response_mime_type="application/json",
                response_schema=Analysis,   # structured output: must match the Analysis fields
                temperature=0.2,            # low creativity: this is a factual summary
            ),
        )
        parsed = response.parsed
        if parsed is None and getattr(response, "text", None):
            parsed = Analysis.model_validate_json(response.text)
    elif provider == "openai":
        if client is None:
            from openai import OpenAI
            client = OpenAI(api_key=api_key, timeout=60)
        response = client.responses.parse(
            model=get_model("openai"), instructions=instructions, input=prompt, text_format=Analysis)
        parsed = response.output_parsed
    else:
        raise ValueError(f"Unknown AI provider: {provider}")
    if parsed is None:
        raise RuntimeError("The model did not return a valid structured answer.")
    return parsed if isinstance(parsed, Analysis) else Analysis.model_validate(parsed)


def load_example(company_name: str, language: str = "English") -> tuple[Analysis, dict] | None:
    """Saved output for a demo company, used when no API key is configured."""
    if not EXAMPLES_PATH.exists():
        return None
    data = json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))
    entry = data.get("companies", {}).get(company_name, {}).get(language)
    if not entry:
        return None
    return Analysis.model_validate(entry), {"source": data.get("source", "saved example"),
                                            "generated_at": data.get("generated_at", "")}


def save_example(company_name: str, language: str, analysis: Analysis, source: str, path: Path = EXAMPLES_PATH):
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"companies": {}}
    data["source"] = source
    data["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    data.setdefault("companies", {}).setdefault(company_name, {})[language] = analysis.model_dump()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def log_call(application_id: int, source: str, model: str, language: str, facts_sheet: str,
             analysis: Analysis | None, checks: dict | None, error: str | None = None, db_path=None) -> None:
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute(
                """INSERT INTO ai_logs (application_id, source, model, language, facts_sheet, output, checks, error)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (application_id, source, model, language, facts_sheet,
                 analysis.model_dump_json() if analysis else None,
                 json.dumps(checks) if checks else None, error))


def latest_log(application_id: int, db_path=None) -> dict | None:
    with closing(get_connection(db_path)) as conn:
        row = conn.execute("""SELECT * FROM ai_logs WHERE application_id = ? AND output IS NOT NULL
                              ORDER BY id DESC LIMIT 1""", (application_id,)).fetchone()
    if not row:
        return None
    row = dict(row)
    row["analysis"] = Analysis.model_validate_json(row["output"])
    row["checks"] = json.loads(row["checks"]) if row["checks"] else {}
    return row
