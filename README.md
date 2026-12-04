# AMANAH Lite

**A contract-aware decision support system for Islamic business financing.**

AMANAH Lite helps a financing officer review a business financing application: it measures the
company's financial health, challenges its projections against its own history, shows how the
choice of contract (akad) changes who carries the risk, and records the officer's review in an
audit trail. An AI model drafts the written analysis, and Python checks every number it writes.

> **Live demo:** _add your Streamlit link here_ · **Demo video:** _add link here_
>
> Independent portfolio prototype. All companies and figures are **fictional**. Not affiliated with
> any bank or financial institution. The app never approves, rejects, scores, or rules on Shariah compliance.

![Dashboard](docs/screenshots/1-dashboard.png)

---

## The problem

Business financing at an Islamic bank is not decided by a single number. For each application an
officer has to judge whether the business can pay, whether its projections are realistic, whether the
proposed contract fits the purpose, and then write it all up so a committee and an auditor can follow
the reasoning. Much of this is manual: re-calculating ratios, comparing forecasts with history by hand,
and writing memos.

Automated credit scoring answers a narrower question (how likely is default, based on past patterns).
AMANAH Lite works on the layer around it: **explaining, challenging and documenting the analysis**, with
the officer firmly in control.

## What it does

| Step | Page | What the officer gets |
|---|---|---|
| 1 | **Financial statements / Dashboard** | Ratios calculated in tested Python: current ratio, net margin, liabilities-to-equity, ROA, revenue growth, repayment coverage. Missing data is shown as "n/a" with a reason, never as a fake zero. |
| 2 | **Projections** | The company's forecast compared with its own history. Five named rules flag aggressive growth, margin jumps, costs lagging sales, arithmetic errors and short history. Three scenarios: company projection, historical trend, stress. |
| 3 | **Risk review** | Rule-based flags across 7 categories, each with its **evidence** and the **rule** that triggered it. The officer records a decision and a written reason for every flag (append-only audit trail). |
| 4 | **AI draft analysis** | A draft memo (facts / assumptions / uncertainties), client-visit questions linked to flags, and text-vs-number inconsistencies. Downloadable as Markdown. |
| 5 | **Contract guide** | The same application under Murabahah, Ijarah, Musyarakah and Mudharabah side by side, plus a Shariah-review checklist referred to qualified personnel. |

### Contract-aware analysis

The contract changes the risk, so it changes the analysis:

- **Murabahah / Ijarah:** principal plus margin (or ujrah) is a fixed obligation. The bank's return is the
  same in every scenario, so **the customer carries the projection risk**.
- **Musyarakah / Mudharabah:** only the capital return is fixed; the bank's profit share moves with actual
  results, so **the bank shares the projection risk** (and under Mudharabah bears the capital loss).
  Coverage is calculated on the profit left *after* the bank's profit share.

![Contract comparison](docs/screenshots/7-contract-chart.png)

### Projection challenge

![Projection checks](docs/screenshots/2-projections.png)
![Scenarios](docs/screenshots/3-scenarios.png)

### Transparent flags and human review

![Risk review](docs/screenshots/4-risk-review.png)

---

## How AI is used, and how it is controlled

| The AI does | The AI does not |
|---|---|
| Rewrite already-calculated facts into a draft memo | Calculate any number |
| Separate facts, assumptions and uncertainties | Approve, reject or score an application |
| Suggest client-visit questions linked to specific flags | Decide Shariah compliance |
| Point out contradictions between the company's text and its numbers | See real customer data |

Safeguards built into the code (`services/ai_service.py`):

1. **Facts sheet in, nothing else.** Python builds a plain-text facts sheet from tested calculations;
   the model receives only that.
2. **Structured output.** The model must return fixed fields (`facts`, `assumptions`, `uncertainties`,
   `questions`, `inconsistencies`).
3. **Invented-number check.** Every number in the answer must appear in the facts sheet; otherwise the
   officer sees a warning.
4. **Language check.** Approval, rejection or compliance wording is flagged.
5. **Flag-link check.** Each question must reference a real flag.
6. **Logged.** Every call is stored with its exact input, output, model and time.
7. **Works without AI.** With no API key, the app shows saved example outputs for the demo companies.

The provider is swappable: **Google Gemini** (free tier) or **OpenAI**, chosen by environment variable.

![AI draft](docs/screenshots/5-ai-draft.png)

---

## Architecture

```
app.py                      Streamlit UI: navigation and pages
charts.py                   Plotly charts
seed_demo_data.py           3 fictional demo companies (loaded automatically on first visit)
generate_examples.py        Regenerate saved AI examples with a live model
database/
  schema.sql                6 tables (below)
  connection.py             SQLite connection
services/
  company_service.py        Applications: validation, saving, formatting
  statement_service.py      Financial statements (database)
  financial_service.py      Ratios, obligation, coverage (pure Python)
  projection_service.py     Projections (database)
  projection_analysis.py    Projection rules and scenarios (pure Python)
  risk_service.py           Rule-based risk flags (pure Python)
  review_service.py         Officer reviews / audit trail
  ai_service.py             Facts sheet, AI call, checks, logging
  akad_service.py           Contract reference and Shariah-review checklist
  akad_comparison.py        Same application under four contracts
tests/                      102 automated tests
```

**Stack:** Python 3.13 · Streamlit · SQLite · pandas · Plotly · Pydantic · Google Gemini / OpenAI · pytest

### Data model

```mermaid
erDiagram
    companies ||--o{ financing_applications : submits
    companies ||--o{ financial_statements : reports
    companies ||--o{ projections : forecasts
    financing_applications ||--o{ flag_reviews : "reviewed in"
    financing_applications ||--o{ ai_logs : "drafted in"

    companies {
        int id PK
        text name
        text industry
        int year_established
    }
    financing_applications {
        int id PK
        int company_id FK
        int requested_amount
        text akad
        text purpose
        int tenor_months
        real expected_margin_pct
        real bank_nisbah_pct
    }
    financial_statements {
        int company_id FK
        int year
        int revenue
        int net_profit
        int current_assets
        int total_liabilities
        int equity
    }
    projections {
        int company_id FK
        int year
        int revenue
        int net_profit
        text assumptions
    }
    flag_reviews {
        int application_id FK
        text flag_key
        text evidence
        text decision
        text reason
        text reviewer
    }
    ai_logs {
        int application_id FK
        text model
        text facts_sheet
        text output
        text checks
    }
```

Money is stored as whole Rupiah (integers) to avoid rounding errors. Reviews and AI logs are append-only.

---

## Key formulas

| Metric | Formula |
|---|---|
| Current ratio | Current assets ÷ Current liabilities |
| Net profit margin | Net profit ÷ Revenue |
| Liabilities-to-equity | Total liabilities ÷ Equity (not meaningful if equity ≤ 0) |
| Return on assets | Net profit ÷ Total assets |
| Annual obligation, Murabahah / Ijarah | Principal × (1 + margin × years) ÷ years |
| Annual obligation, Musyarakah / Mudharabah | Principal ÷ years (capital return) |
| Repayment coverage | Net profit (after bank profit share, for profit-sharing) ÷ annual obligation |
| Historical growth | (Last revenue ÷ first revenue)^(1 / years) − 1 |

Rule thresholds are named constants at the top of `projection_analysis.py` and `risk_service.py`, and
are shown in the app. They are review prompts, **not a validated credit-risk model**.

---

## Run it locally

```bash
git clone https://github.com/<your-username>/amanah-lite.git
cd amanah-lite
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m pytest                # 102 tests
streamlit run app.py
```

Optional live AI: copy `.env.example` to `.env` and add a `GEMINI_API_KEY` (free at Google AI Studio)
or an `OPENAI_API_KEY`. Without a key the app uses saved examples.

---

## Limitations

- Net profit is used in place of cash flow; there is no cash-flow statement.
- Margin is treated as flat; other existing debts of the customer are not included.
- For profit-sharing contracts the nisbah is applied to the whole company's profit, not a ring-fenced project.
- Benchmarks come from the company's own history only, not industry data.
- Keyword checks for contract fit and business-activity screening are deliberately simple prompts.
- Reviewer names are typed, not authenticated; there are no user roles.
- SQLite on a free cloud host resets when the app restarts (demo data reloads automatically).
- Free-tier AI usage may be used by the provider to improve its products; acceptable only because all data is fictional.

## Possible improvements

- Cash-flow statement and a proper debt-service coverage ratio
- Industry benchmarks for growth and margins
- User accounts with roles (officer, reviewer, Shariah personnel) and approval workflow
- Bank-hosted or approved AI model, with data-residency controls for real customer data
- Document upload with AI extraction of financial statements (officer confirms every figure)
- PostgreSQL and an API layer for integration with a loan origination system

## Disclaimer

AMANAH Lite is an independent learning and portfolio project. It is not a production system and not
financial, legal or Shariah advice. Contract summaries are orientation only; the authoritative
references are the DSN-MUI fatwas cited in the app, a bank's internal policies, and its Shariah
Supervisory Board.
