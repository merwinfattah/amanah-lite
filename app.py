"""AMANAH Lite — Streamlit entry point. Run with:  streamlit run app.py"""
import os
from datetime import date

from dotenv import load_dotenv

import streamlit as st

from database.connection import init_db
from services import company_service as cs
from services import financial_service as fs
from services import statement_service as ss
from services import projection_service as ps
from services import projection_analysis as pa
from services import risk_service as rs
from services import review_service as rv
from services import ai_service as ai
from seed_demo_data import reset, seed
from services import akad_service as ak
from services import akad_comparison as ac
import charts

st.set_page_config(page_title="AMANAH Lite", page_icon="🏦", layout="wide")
init_db()
load_dotenv()


def _secret(name):
    """Local: .env file. Streamlit Cloud: app secrets. None if neither is set."""
    value = os.getenv(name)
    if value and not value.startswith("your-"):
        return value
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def get_ai_config():
    """(provider, key) for the configured AI provider, or (None, None)."""
    keys = {"gemini": _secret("GEMINI_API_KEY"), "openai": _secret("OPENAI_API_KEY")}
    provider = ai.get_provider(keys)
    return provider, keys.get(provider) if provider else None

st.title("AMANAH Lite")
st.caption(
    "Contract-aware financing analysis assistant · Independent portfolio prototype · "
    "Fictional data only · Not affiliated with any bank"
)

# First visit (e.g. a fresh cloud deployment): load the fictional demo companies automatically.
if not ss.list_companies():
    seed()


def new_application_page():
    st.header("New financing application")

    # Outside the form so the fields below can change immediately when akad changes.
    akad = st.selectbox("Proposed financing structure (akad)", cs.AKAD_OPTIONS)
    st.info(cs.AKAD_DESCRIPTIONS[akad])

    with st.form("application_form", clear_on_submit=False):
        left, right = st.columns(2)

        with left:
            st.subheader("Company")
            company_name = st.text_input("Company name *")
            industry = st.selectbox("Industry *", cs.INDUSTRIES)
            year_established = st.number_input(
                "Year established *", min_value=1900, max_value=date.today().year,
                value=2018, step=1,
            )
            business_description = st.text_area("Business description")

        with right:
            st.subheader("Financing request")
            requested_amount = st.number_input(
                "Requested amount (IDR) *", min_value=0, value=0, step=10_000_000,
            )
            tenor_months = st.number_input(
                "Tenor (months) *", min_value=1, max_value=360, value=36, step=1,
            )
            purpose = st.text_area("Purpose of financing *",
                                   placeholder="e.g. Buy a delivery truck to expand distribution")

            asset_description = ""
            expected_margin_pct = None
            bank_nisbah_pct = None

            if akad in cs.ASSET_BASED_AKAD:
                asset_description = st.text_input(
                    "Asset description *", placeholder="e.g. 1 unit Isuzu Elf box truck, 2024")
                expected_margin_pct = st.number_input(
                    "Expected annual margin / ujrah (%) *", min_value=0.0, max_value=50.0,
                    value=10.0, step=0.5)
            else:
                asset_description = st.text_input("Asset description (optional)")
                bank_nisbah_pct = st.number_input(
                    "Bank profit-sharing ratio / nisbah (%) *", min_value=0.0, max_value=100.0,
                    value=30.0, step=1.0)

        submitted = st.form_submit_button("Save application", type="primary")

    if submitted:
        data = {
            "company_name": company_name,
            "industry": industry,
            "year_established": int(year_established),
            "business_description": business_description,
            "requested_amount": int(requested_amount),
            "akad": akad,
            "purpose": purpose,
            "asset_description": asset_description,
            "tenor_months": int(tenor_months),
            "expected_margin_pct": expected_margin_pct,
            "bank_nisbah_pct": bank_nisbah_pct,
        }
        errors = cs.validate_application(data)
        if errors:
            for e in errors:
                st.error(e)
        else:
            app_id = cs.create_application(data)
            st.success(
                f"Saved application #{app_id} for {company_name.strip()} — "
                f"{cs.format_idr(requested_amount)} via {akad}. "
                "Next: add its financial statements, then projections, then open Risk review."
            )


def saved_applications_page():
    st.header("Saved applications")
    df = cs.list_applications()

    if df.empty:
        st.info("No applications yet. Create one under 'New application'.")
        return

    c1, c2 = st.columns(2)
    c1.metric("Applications", len(df))
    c2.metric("Total requested", cs.format_idr(df["requested_amount"].sum()))

    view = df.copy()
    view["requested_amount"] = view["requested_amount"].map(cs.format_idr)
    view = view.rename(columns={
        "application_id": "ID", "company": "Company", "industry": "Industry",
        "year_established": "Est.", "akad": "Akad", "requested_amount": "Requested",
        "tenor_months": "Tenor (mo)", "expected_margin_pct": "Margin %",
        "bank_nisbah_pct": "Bank nisbah %", "purpose": "Purpose",
        "asset_description": "Asset", "status": "Status", "created_at": "Created",
    })
    st.dataframe(view, width="stretch", hide_index=True)


def _fmt(result, kind):
    """Format a MetricResult for display, or explain why it is unavailable."""
    if not result.available:
        return f"n/a — {result.note}"
    return f"{result.value:.2f}x" if kind == "x" else f"{result.value:.1%}"


METRIC_KINDS = {"current_ratio": "x", "net_profit_margin": "%", "debt_to_equity": "x",
                "roa": "%", "revenue_growth": "%"}

STATEMENT_LABELS = {
    "revenue": "Revenue", "cogs": "Cost of goods sold", "operating_expenses": "Operating expenses",
    "net_profit": "Net profit (negative = loss)", "current_assets": "Current assets",
    "current_liabilities": "Current liabilities", "total_assets": "Total assets",
    "total_liabilities": "Total liabilities", "equity": "Equity",
}


def pick_company(key):
    """Company dropdown. Returns the company id, or None if there are no companies."""
    companies = ss.list_companies()
    if not companies:
        st.info("No companies yet. Create an application first, or load the demo data from the sidebar.")
        return None
    # Label includes the id so two companies with the same name stay distinct.
    options = {f'{c["name"]} (#{c["id"]})': c["id"] for c in companies}
    return options[st.selectbox("Company", list(options), key=key)]


def statements_table(statements):
    table = {"Item": [STATEMENT_LABELS[f] for f in ss.STATEMENT_FIELDS]}
    for s in statements:
        table[str(s["year"])] = [cs.format_idr(s[f]) for f in ss.STATEMENT_FIELDS]
    st.dataframe(table, hide_index=True, width="stretch")


def ratios_table(statements):
    rows = fs.calculate_metrics(statements)
    table = {"Metric": [fs.METRIC_INFO[k]["label"] for k in METRIC_KINDS]}
    for r in rows:
        table[str(r["year"])] = [_fmt(r["metrics"][k], kind) for k, kind in METRIC_KINDS.items()]
    st.dataframe(table, hide_index=True, width="stretch")


def _delta(cur, prev, kind):
    """Change vs previous year for st.metric, or None if either year is unavailable."""
    if prev is None or not cur.available or not prev.available:
        return None
    d = cur.value - prev.value
    return f"{d:+.2f}x" if kind == "x" else f"{d * 100:+.1f} pp"


def dashboard_page():
    with st.expander("About this prototype", icon=":material/info:"):
        st.markdown(
            "**AMANAH Lite** helps a financing officer at an Islamic bank review a business financing "
            "application.\n\n"
            "1. **Dashboard / Financial statements:** ratios calculated in tested Python code.\n"
            "2. **Projections:** the company's forecast compared with its own history, with three scenarios.\n"
            "3. **Risk review:** transparent rule-based flags, each with evidence; the officer records a "
            "decision and reason for every flag (audit trail).\n"
            "4. **AI draft:** an AI model rewrites the calculated facts into a draft memo and client-visit "
            "questions. Python checks every number it writes.\n"
            "5. **Contract guide:** how Murabahah, Musyarakah, Mudharabah and Ijarah change the analysis; "
            "Shariah matters are referred to qualified personnel.\n\n"
            "The app never approves, rejects, scores, or rules on Shariah compliance. "
            "All companies and figures are fictional. Try **UD Tani Makmur** in Projections and Risk review.")
    st.header("Company dashboard")
    company_id = pick_company("dash_company")
    if company_id is None:
        return
    statements = ss.list_statements(company_id)
    if not statements:
        st.info("This company has no financial statements yet. Add them under 'Financial statements'.")
        return

    mode = "dark" if st.context.theme.type == "dark" else "light"
    rows = fs.calculate_metrics(statements)
    latest, prev = rows[-1], (rows[-2] if len(rows) > 1 else None)
    latest_s, prev_s = statements[-1], (statements[-2] if len(statements) > 1 else None)
    st.caption(f"Latest year: {latest['year']} · {fs.history_status(statements)}")

    # ---- KPI tiles ----
    k1, k2, k3, k4, k5 = st.columns(5)
    rev_delta = None
    if prev_s and prev_s.get("revenue"):
        rev_delta = f"{(latest_s['revenue'] - prev_s['revenue']) / prev_s['revenue']:+.1%}"
    k1.metric("Revenue", cs.format_idr_short(latest_s["revenue"]), rev_delta, border=True, height="stretch")
    for col, key, kind, inverse in [
        (k2, "net_profit_margin", "%", False),
        (k3, "current_ratio", "x", False),
        (k4, "debt_to_equity", "x", True),   # lower leverage is better -> inverted colors
    ]:
        cur = latest["metrics"][key]
        col.metric(fs.METRIC_INFO[key]["label"], _fmt(cur, kind) if cur.available else "n/a",
                   _delta(cur, prev["metrics"][key] if prev else None, kind),
                   delta_color="inverse" if inverse else "normal",
                   help=cur.note or fs.METRIC_INFO[key]["formula"], border=True, height="stretch")

    apps = ss.list_company_applications(company_id)
    if apps:
        a = apps[-1]
        ob = fs.annual_obligation(a["requested_amount"], a["tenor_months"], a["akad"], a["expected_margin_pct"])
        cov = fs.coverage_for(latest_s["net_profit"], ob, a["akad"], a["bank_nisbah_pct"])
        k5.metric("Repayment coverage", _fmt(cov, "x") if cov.available else "n/a",
                  f"#{a['id']} {a['akad']}", delta_color="off", delta_arrow="off",
                  help=f"{fs.REPAYMENT_INFO['formula']}. {cov.note or ob.note}", border=True, height="stretch")
    else:
        k5.metric("Repayment coverage", "n/a", help="No financing application for this company", border=True, height="stretch")

    # ---- Charts ----
    st.plotly_chart(charts.revenue_cost_profit_chart(statements, mode), width="stretch",
                    config={"displayModeBar": False})
    c1, c2, c3 = st.columns(3)
    with c1:
        st.plotly_chart(charts.ratio_trend_chart(statements, "current_ratio", mode, 1.0, "1.0x"),
                        width="stretch", config={"displayModeBar": False})
    with c2:
        st.plotly_chart(charts.ratio_trend_chart(statements, "net_profit_margin", mode, 0.0, "break-even"),
                        width="stretch", config={"displayModeBar": False})
    with c3:
        st.plotly_chart(charts.ratio_trend_chart(statements, "debt_to_equity", mode),
                        width="stretch", config={"displayModeBar": False})

    with st.expander("View the data behind these charts"):
        statements_table(statements)
        ratios_table(statements)
    st.caption("Decision support only. Indicators help the financing officer review the case; they are not an approval.")


def financial_statements_page():
    st.header("Financial statements")
    company_id = pick_company("fs_company")
    if company_id is None:
        return
    statements = ss.list_statements(company_id)

    # ---- Entry form ----
    with st.expander("Add or update a year", expanded=not statements):
        st.caption("Saving a year that already exists replaces it. Amounts in whole IDR. "
                   "Balance sheet fields are optional but needed for liquidity and leverage ratios.")
        with st.form("statement_form"):
            year = st.number_input("Year *", min_value=1990, max_value=date.today().year,
                                   value=date.today().year - 1, step=1)
            inc, bal = st.columns(2)
            values = {}
            with inc:
                st.markdown("**Income statement**")
                for f in ["revenue", "cogs", "operating_expenses", "net_profit"]:
                    values[f] = st.number_input(STATEMENT_LABELS[f] + (" *" if f in ("revenue", "net_profit") else ""),
                                                value=None, step=1_000_000, key=f"in_{f}")
            with bal:
                st.markdown("**Balance sheet**")
                for f in ["current_assets", "current_liabilities", "total_assets", "total_liabilities", "equity"]:
                    values[f] = st.number_input(STATEMENT_LABELS[f], value=None, step=1_000_000, key=f"in_{f}")
            if st.form_submit_button("Save year", type="primary"):
                data = {"year": int(year), **{k: (None if v is None else int(v)) for k, v in values.items()}}
                errors = ss.validate_statement(data)
                if errors:
                    for e in errors:
                        st.error(e)
                else:
                    ss.save_statement(company_id, data)
                    st.success(f"Saved {int(year)}.")
                    st.rerun()

    if not statements:
        return

    st.caption(fs.history_status(statements))
    for s in statements:
        warning = fs.balance_check(s)
        if warning:
            st.warning(warning)

    # ---- Statements table ----
    st.subheader("Reported figures")
    statements_table(statements)

    # ---- Ratios ----
    st.subheader("Financial ratios")
    ratios_table(statements)

    with st.expander("What these ratios mean, and their limitations"):
        for info in list(fs.METRIC_INFO.values()) + [fs.REPAYMENT_INFO]:
            st.markdown(f"**{info['label']}** = {info['formula']}  \n"
                        f"{info['meaning']}  \n*Limitation:* {info['limitation']}")

    # ---- Repayment capacity ----
    st.subheader("Repayment capacity")
    latest = statements[-1]
    for a in ss.list_company_applications(company_id):
        ob = fs.annual_obligation(a["requested_amount"], a["tenor_months"], a["akad"], a["expected_margin_pct"])
        cov = fs.coverage_for(latest["net_profit"], ob, a["akad"], a["bank_nisbah_pct"])
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Application #{a['id']} · {a['akad']}", cs.format_idr(a["requested_amount"]),
                  help=f"Tenor {a['tenor_months']} months")
        c2.metric("Est. annual obligation", cs.format_idr(ob.value) if ob.available else "n/a", help=ob.note)
        c3.metric(f"Coverage ({latest['year']} profit)", _fmt(cov, "x"), help=fs.REPAYMENT_INFO["formula"])
        if not cov.available:
            st.caption(f"Coverage not available: {cov.note}")
    st.caption("Decision support only. Coverage is an indicator for the financing officer, not an approval.")


SEVERITY_DISPLAY = {  # status shown with an icon and a word, never color alone
    "high": (st.error, ":material/error:", "High"),
    "caution": (st.warning, ":material/warning:", "Caution"),
    "info": (st.info, ":material/info:", "Note"),
}


def projections_page():
    st.header("Projection assessment")
    company_id = pick_company("proj_company")
    if company_id is None:
        return
    statements = ss.list_statements(company_id)
    projections = ps.list_projections(company_id)
    base = pa.historical_baseline(statements)
    last_actual = base["last_year"] if base else None

    # ---- Historical benchmark ----
    if base:
        b1, b2, b3 = st.columns(3)
        b1.metric(f"Historical revenue growth ({base['first_year']}–{base['last_year']})",
                  f"{base['cagr']:.1%} / year" if base["cagr"] is not None else "n/a",
                  help=base["cagr_note"] or "Compound annual growth rate of actual revenue", border=True)
        b2.metric("Average net margin", f"{base['avg_margin']:.1%}" if base["avg_margin"] is not None else "n/a",
                  border=True)
        b3.metric("Historical margin range",
                  f"{base['min_margin']:.1%} – {base['max_margin']:.1%}" if base["max_margin"] is not None else "n/a",
                  border=True)
    else:
        st.warning("No actual financial statements yet, so projections can't be compared with history. "
                   "Add them under 'Financial statements' first.")

    # ---- Entry form ----
    with st.expander("Add or update a projected year", expanded=not projections):
        with st.form("projection_form"):
            default_year = (last_actual or date.today().year) + 1 + len(projections)
            year = st.number_input("Year *", min_value=1990, max_value=2100, value=default_year, step=1)
            c1, c2, c3 = st.columns(3)
            revenue = c1.number_input("Projected revenue *", value=None, step=10_000_000)
            expenses = c2.number_input("Projected total expenses", value=None, step=10_000_000)
            net_profit = c3.number_input("Projected net profit *", value=None, step=10_000_000)
            assumptions = st.text_area("Key assumptions stated by the company",
                                       placeholder="e.g. New supply contract with a minimarket chain")
            if st.form_submit_button("Save projection", type="primary"):
                data = {"year": int(year), "revenue": None if revenue is None else int(revenue),
                        "expenses": None if expenses is None else int(expenses),
                        "net_profit": None if net_profit is None else int(net_profit),
                        "assumptions": assumptions}
                errors = ps.validate_projection(data, last_actual)
                if errors:
                    for e in errors:
                        st.error(e)
                else:
                    ps.save_projection(company_id, data, last_actual)
                    st.rerun()

    if not projections:
        return

    # ---- Projection table ----
    st.subheader("Submitted projections")
    prev_rev = base["last_revenue"] if base else None
    rows = []
    for p in projections:
        growth = f"{(p['revenue'] - prev_rev) / prev_rev:+.1%}" if prev_rev else "n/a"
        margin = f"{p['net_profit'] / p['revenue']:.1%}" if p["revenue"] else "n/a"
        rows.append({"Year": str(p["year"]), "Revenue": cs.format_idr(p["revenue"]),
                     "Growth vs prior year": growth, "Expenses": cs.format_idr(p["expenses"]),
                     "Net profit": cs.format_idr(p["net_profit"]), "Net margin": margin,
                     "Company's assumption": p["assumptions"] or "—"})
        prev_rev = p["revenue"]
    st.dataframe(rows, hide_index=True, width="stretch")
    with st.popover("Delete a projected year"):
        y = st.selectbox("Year", [p["year"] for p in projections])
        if st.button("Delete", type="secondary"):
            ps.delete_projection(company_id, y)
            st.rerun()

    # ---- Assumption checks ----
    st.subheader("Assumption checks")
    flags = pa.assess_projections(statements, projections)
    if not flags:
        st.success("No projection exceeded the rule thresholds. This does not mean the projection is "
                   "achievable; it means nothing unusual was detected against the company's own history.",
                   icon=":material/check_circle:")
    order = {"high": 0, "caution": 1, "info": 2}
    for f in sorted(flags, key=lambda f: (order[f.severity], f.year or 0)):
        show, icon, word = SEVERITY_DISPLAY[f.severity]
        show(f"**{word}:** {f.message}", icon=icon)
    with st.expander("Rules used for these checks"):
        for name, text in pa.RULES:
            st.markdown(f"- **{name}:** {text}")
        st.caption("Thresholds are simple review prompts set for this prototype, not a validated credit-risk model.")

    # ---- Scenarios ----
    st.subheader("Scenarios")
    scenarios = pa.build_scenarios(statements, projections)
    labels = {k: v[0] for k, v in pa.SCENARIO_INFO.items()}
    apps = ss.list_company_applications(company_id)
    app = apps[-1] if apps else None
    ob = fs.annual_obligation(app["requested_amount"], app["tenor_months"], app["akad"],
                              app["expected_margin_pct"]) if app else None
    mode = "dark" if st.context.theme.type == "dark" else "light"
    st.plotly_chart(charts.scenario_profit_chart(statements, scenarios, labels,
                                                 ob.value if ob and ob.available else None, mode),
                    width="stretch", config={"displayModeBar": False})

    table = []
    for name, rows_ in scenarios.items():
        for r in rows_:
            row = {"Scenario": labels[name], "Year": str(r["year"]),
                   "Revenue": cs.format_idr_short(r["revenue"]),
                   "Net profit": cs.format_idr_short(r["net_profit"])}
            if ob and ob.available:
                cov = fs.coverage_for(r["net_profit"], ob, app["akad"], app["bank_nisbah_pct"])
                row["Repayment coverage"] = f"{cov.value:.2f}x" if cov.available else f"n/a — {cov.note}"
            if app and app["akad"] in cs.PROFIT_SHARING_AKAD:
                share = pa.bank_profit_share(r["net_profit"], app["bank_nisbah_pct"])
                row[f"Bank profit share ({app['bank_nisbah_pct']:.0f}% nisbah)"] = cs.format_idr_short(share)
            table.append(row)
    st.dataframe(table, hide_index=True, width="stretch")

    for name, (label, desc) in pa.SCENARIO_INFO.items():
        if name in scenarios:
            st.markdown(f"- **{label}:** {desc}")
    if "base" not in scenarios:
        st.caption("Base and pessimistic scenarios need at least one year of actual figures with revenue.")
    if app:
        if app["akad"] in cs.PROFIT_SHARING_AKAD:
            st.info(f"Application #{app['id']} is **{app['akad']}**: the bank's return is a share of actual profit, "
                    "so it rises and falls with these scenarios. A loss year pays the bank no profit share"
                    + (", and under Mudharabah the capital loss is borne by the bank." if app["akad"] == "Mudharabah" else "."),
                    icon=":material/handshake:")
        else:
            st.info(f"Application #{app['id']} is **{app['akad']}**: the payment schedule is fixed, so what matters "
                    "is whether profit stays above the obligation line in every scenario.",
                    icon=":material/receipt_long:")
    st.caption("Decision support only. Scenarios are mechanical what-ifs based on the company's own history, not forecasts.")


DECISION_ICONS = {"Accepted": ":material/task_alt:", "Needs follow-up": ":material/pending_actions:",
                  "Dismissed": ":material/do_not_disturb_on:"}

def ai_section(app, company, statements, projections, flags):
    st.subheader("AI draft analysis")
    st.caption("The AI only rewrites figures that were already calculated above into a draft for the officer. "
               "It does not calculate, score, recommend a decision, or assess Shariah compliance.")
    facts = ai.build_facts_sheet(company, app, statements, projections, flags)
    provider, key = get_ai_config()
    col1, col2 = st.columns([1, 3])
    language = col1.selectbox("Language", list(ai.LANGUAGE_NOTE), key="ai_lang")

    if key:
        model = ai.get_model(provider)
        col2.caption(f"Live AI: {model} ({provider})")
        if col2.button("Generate AI draft", type="primary"):
            with st.spinner("Asking the model..."):
                try:
                    analysis = ai.generate_analysis(facts, key, language, provider)
                    checks = ai.run_checks(analysis, facts, flags, company["name"])
                    ai.log_call(app["id"], "live", model, language, facts, analysis, checks)
                except Exception as e:  # network, quota, invalid key...
                    ai.log_call(app["id"], "live", model, language, facts, None, None, error=str(e)[:500])
                    # Kept in session state so the message survives the page refresh below.
                    st.session_state["ai_error"] = (f"The AI call failed ({type(e).__name__}: {str(e)[:120]}). "
                                                    "The rest of the app is unaffected.")
            st.rerun()
    else:
        col2.caption("No API key configured, so live generation is off. You can view a saved example "
                     "for the demo companies.")
        if col2.button("Show saved example"):
            loaded = ai.load_example(company["name"], language)
            if loaded is None:
                st.info("No saved example for this company and language. Add an API key to generate one.")
            else:
                analysis, meta = loaded
                checks = ai.run_checks(analysis, facts, flags, company["name"])
                ai.log_call(app["id"], "example", meta["source"], language, facts, analysis, checks)
                st.rerun()

    if "ai_error" in st.session_state:
        st.error(st.session_state.pop("ai_error"), icon=":material/cloud_off:")

    log = ai.latest_log(app["id"])
    if not log:
        return
    a, checks = log["analysis"], log["checks"]
    source = "live call" if log["source"] == "live" else "saved example"
    st.warning(f"**AI-generated draft. Verify before use.** · {source} · {log['model']} · "
               f"{log['language']} · {log['created_at']}", icon=":material/smart_toy:")
    if log["facts_sheet"] != facts:
        st.warning("The figures have changed since this draft was made. Generate it again.",
                   icon=":material/update:")
    if checks.get("unverified_numbers"):
        st.error("Numbers not found in the facts sheet (check them, the AI may have invented or "
                 "re-calculated them): " + ", ".join(checks["unverified_numbers"]), icon=":material/rule:")
    if checks.get("forbidden_language"):
        st.error("The draft uses decision or compliance language it was told not to use: "
                 + ", ".join(checks["forbidden_language"]), icon=":material/gpp_bad:")
    if checks.get("unknown_flag_keys"):
        st.warning("Some questions reference flags that don't exist: " + ", ".join(checks["unknown_flag_keys"]))
    if not any(checks.values()):
        st.success("Automatic checks passed: every number appears in the facts sheet, no decision or "
                   "compliance language, all questions linked to real flags.", icon=":material/verified:")

    c1, c2, c3 = st.columns(3)
    for col, title, items in [(c1, "Facts", a.facts), (c2, "Assumptions", a.assumptions),
                              (c3, "Uncertainties", a.uncertainties)]:
        with col.container(border=True):
            st.markdown(f"**{title}**")
            st.markdown("\n".join(f"- {i}" for i in items) or "—")
    titles = {f.key: f.title for f in flags}
    st.markdown("**Questions for the client visit**")
    for i, q in enumerate(a.questions, 1):
        tag = titles.get(q.flag_key, "General" if q.flag_key == "GENERAL" else f"unknown flag {q.flag_key}")
        st.markdown(f"{i}. {q.question}  \n   <small>Follows up: {tag}</small>", unsafe_allow_html=True)
    st.markdown("**Inconsistencies between text and numbers**")
    st.markdown("\n".join(f"- {i}" for i in a.inconsistencies) or "None found.")

    with st.expander("What the AI was given (facts sheet)"):
        st.code(log["facts_sheet"], language=None)
    st.download_button("Download draft memo (Markdown)", ai_memo_markdown(app, company, flags, log),
                       file_name=f"draft_memo_application_{app['id']}.md")


def ai_memo_markdown(app, company, flags, log):
    a = log["analysis"]
    reviews = rv.latest_reviews(app["id"])
    lines = [f"# Draft financing analysis memo: application #{app['id']}",
             f"*{company['name']} · {app['akad']} · {cs.format_idr(app['requested_amount'])} · "
             f"{app['tenor_months']} months*", "",
             "> DRAFT. Prepared with AMANAH Lite (independent portfolio prototype, fictional data). "
             "AI-written sections must be verified by the officer. No decision or Shariah ruling is made here.", "",
             "## Facts", *[f"- {x}" for x in a.facts], "",
             "## Assumptions", *[f"- {x}" for x in a.assumptions], "",
             "## Uncertainties", *[f"- {x}" for x in a.uncertainties], "",
             "## Risk flags and officer review"]
    for f in flags:
        r = reviews.get(f.key)
        status = f"{r['decision']} by {r['reviewer']}: {r['reason']}" if r else "Not yet reviewed"
        lines.append(f"- **{f.severity.upper()} · {f.title}**: {f.evidence} *Review: {status}*")
    ref = ak.shariah_referral(app, flags)
    lines += ["", "## Shariah review referral", f"*{ref['fatwa']}*", *[f"- [ ] {c}" for c in ref["checklist"]],
              f"*{ref['note']}*"]
    lines += ["", "## Questions for the client visit", *[f"{i}. {q.question}" for i, q in enumerate(a.questions, 1)],
              "", "## Inconsistencies", *([f"- {x}" for x in a.inconsistencies] or ["- None found."]), "",
              f"*AI source: {log['model']} ({log['source']}), {log['created_at']}.*"]
    return "\n".join(lines)


COMPARISON_SCENARIO_LABELS = {"optimistic": "Company projection", "base": "Historical trend",
                              "pessimistic": "Stress", "actual": "Latest actual year"}


def contract_comparison_section():
    st.subheader("Compare contracts for an application")
    st.caption("The same application, calculated under each of the four contracts. This shows who carries "
               "which risk. It is not a recommendation: contract choice depends on the bank's policy, the "
               "customer's need and Shariah review.")
    apps = rv.list_applications_with_company()
    if not apps:
        st.info("No applications yet.")
        return
    labels = {f"#{a['id']} · {a['company_name']} · proposed {a['akad']}": a for a in apps}
    app = labels[st.selectbox("Financing application", list(labels), key="cmp_app")]
    c1, c2 = st.columns(2)
    margin = c1.number_input("Assumed annual margin / ujrah for Murabahah and Ijarah (%)", 0.5, 50.0,
                             float(app["expected_margin_pct"] or 10.0), 0.5, key=f"cmp_m_{app['id']}")
    nisbah = c2.number_input("Assumed bank profit-sharing ratio for Musyarakah and Mudharabah (%)", 1.0, 99.0,
                             float(app["bank_nisbah_pct"] or 30.0), 1.0, key=f"cmp_n_{app['id']}")
    company = {"name": app["company_name"], "business_description": app["business_description"]}
    statements = ss.list_statements(app["company_id"])
    projections = ps.list_projections(app["company_id"])
    result = ac.compare(company, app, statements, projections, margin, nisbah)
    if not result["scenarios"]:
        st.info("This company has no financial statements yet, so contracts can't be compared.")
        return

    names = [n for n in ac.SCENARIO_ORDER if n in result["scenarios"]]
    year = result["scenarios"][names[0]][0]
    cols = {akad + (" (proposed)" if akad == app["akad"] else ""): c for akad, c in result["contracts"].items()}

    def fit_text(c):
        if not c["fit"]:
            return "No rule-based issue found"
        return "; ".join(f"{SEVERITY_DISPLAY[f.severity][2]}: {f.title}" for f in c["fit"])

    rows = {"Type": [c["type"] for c in cols.values()],
            "Fixed annual payment to bank": [cs.format_idr_short(c["obligation"].value) for c in cols.values()],
            "Bank's return": [c["return_type"] for c in cols.values()]}
    for n in names:
        rows[f"Bank's return · {COMPARISON_SCENARIO_LABELS[n]} {year}"] = [
            cs.format_idr_short(c["scenarios"][n]["bank_return"]) for c in cols.values()]
    for n in names:
        rows[f"Payment coverage · {COMPARISON_SCENARIO_LABELS[n]} {year}"] = [
            (f"{v.value:.2f}x" if v.available else f"n/a ({v.note})")
            for v in (c["scenarios"][n]["coverage"] for c in cols.values())]
    rows["Who bears a business loss"] = [c["loss"] for c in cols.values()]
    rows["Fit with the stated purpose"] = [fit_text(c) for c in cols.values()]
    import pandas as pd
    st.table(pd.DataFrame(rows, index=list(cols)).T)

    mode = "dark" if st.context.theme.type == "dark" else "light"
    st.plotly_chart(charts.contract_return_chart(result, COMPARISON_SCENARIO_LABELS, mode),
                    width="stretch", config={"displayModeBar": False})

    # Plain-language reading of the comparison, generated from the numbers above.
    fixed = result["contracts"]["Murabahah"]
    shared = result["contracts"]["Musyarakah"]
    worst = names[-1]
    if len(names) > 1:
        lo = min(s["bank_return"] for s in shared["scenarios"].values())
        hi = max(s["bank_return"] for s in shared["scenarios"].values())
        cov = fixed["scenarios"][worst]["coverage"]
        st.info(
            f"**Who carries the projection risk.** Under Murabahah and Ijarah the bank earns "
            f"{cs.format_idr_short(fixed['scenarios'][worst]['bank_return'])} a year in every scenario, so the "
            f"customer carries the risk: coverage in the {COMPARISON_SCENARIO_LABELS[worst].lower()} case is "
            f"{f'{cov.value:.2f}x' if cov.available else 'n/a'}. Under Musyarakah and Mudharabah the bank's return "
            f"ranges from {cs.format_idr_short(lo)} to {cs.format_idr_short(hi)}, so the bank shares that risk; "
            "under Mudharabah it also bears the capital loss.", icon=":material/balance:")
    st.caption("Payment coverage = profit left after the bank's profit share ÷ fixed annual payment "
               "(principal + margin/ujrah, or capital return for profit-sharing). Margin and nisbah are "
               "assumptions you can change above. Simplifications: flat margin; profit share applied to the "
               "whole company's profit.")


def contract_guide_page():
    st.header("Contract guide")
    contract_comparison_section()
    st.divider()
    st.subheader("Reference: the four contracts")
    st.caption(ak.DISCLAIMER)
    import pandas as pd
    akads = list(ak.AKAD_GUIDE)
    table = pd.DataFrame({name: [ak.AKAD_GUIDE[name][key] for _, key in ak.COMPARISON_ROWS] for name in akads},
                         index=[label for label, _ in ak.COMPARISON_ROWS])
    st.table(table)  # static table: wraps long text so all four contracts are visible
    st.info(ak.LATE_PAYMENT, icon=":material/gavel:")
    for tab, name in zip(st.tabs(akads), akads):
        g = ak.AKAD_GUIDE[name]
        with tab:
            st.markdown(f"**{name}** · {g['type']}  \n{g['how']}")
            st.caption(g["fatwa"])
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Structural requirements**")
                st.markdown("\n".join(f"- {r}" for r in g["requirements"]))
            with c2:
                st.markdown("**Shariah review checklist** (for qualified personnel)")
                st.markdown("\n".join(f"- {r}" for r in g["checklist"]))
            st.markdown(f"**How AMANAH Lite treats {name}:** " + (
                "repayment coverage uses principal plus the agreed margin / ujrah as a fixed obligation."
                if name in cs.ASSET_BASED_AKAD else
                "only the return of capital is treated as an obligation; the bank's profit share is shown per "
                "scenario because it depends on actual results."))


def shariah_referral_section(app, flags):
    ref = ak.shariah_referral(app, flags)
    st.subheader("Shariah review referral")
    st.caption(ref["note"])
    with st.container(border=True):
        st.markdown(f"**Contract:** {ref['akad']} · *{ref['fatwa']}*")
        if ref["flags"]:
            st.markdown("**Raised by the rules above:** " + "; ".join(f.title for f in ref["flags"]))
        st.markdown("**Checklist for qualified Shariah personnel**")
        st.markdown("\n".join(f"- [ ] {item}" for item in ref["checklist"]))


def risk_review_page():
    st.header("Risk review")
    apps = rv.list_applications_with_company()
    if not apps:
        st.info("No applications yet. Create one first, or load the demo data from the sidebar.")
        return
    labels = {f"#{a['id']} · {a['company_name']} · {a['akad']} · {cs.format_idr_short(a['requested_amount'])}": a
              for a in apps}
    app = labels[st.selectbox("Financing application", list(labels), key="risk_app")]
    reviewer = st.text_input("Reviewer name (recorded with every decision)", key="reviewer_name",
                             placeholder="e.g. Officer A. Rahman (fictional)")

    company = {"name": app["company_name"], "business_description": app["business_description"],
               "industry": app["industry"]}
    statements = ss.list_statements(app["company_id"])
    projections = ps.list_projections(app["company_id"])
    flags = rs.build_risk_flags(company, app, statements, projections)
    reviews = rv.latest_reviews(app["id"])
    counts = rs.severity_counts(flags)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("High", counts["high"], border=True)
    c2.metric("Caution", counts["caution"], border=True)
    c3.metric("Note", counts["info"], border=True)
    reviewed = sum(1 for f in flags if f.key in reviews)
    c4.metric("Reviewed by officer", f"{reviewed} / {len(flags)}", border=True)
    st.caption("Flags are review prompts from transparent rules, not a credit score. "
               "They do not approve or reject the application.")

    if not flags:
        st.success("No rule was triggered. The officer should still review the full case.",
                   icon=":material/check_circle:")

    order = {"high": 0, "caution": 1, "info": 2}
    for category in rs.CATEGORIES:
        group = sorted([f for f in flags if f.category == category], key=lambda f: order[f.severity])
        if not group:
            continue
        st.subheader(category)
        if category == "Contract / Shariah review":
            st.caption("This tool does not determine Shariah compliance. These items are referred to "
                       "qualified Shariah personnel.")
        for f in group:
            _, icon, word = SEVERITY_DISPLAY[f.severity]
            with st.container(border=True):
                st.markdown(f"{icon} **{word} · {f.title}**")
                st.write(f.evidence)
                st.caption(f"Rule: {f.rule}")
                r = reviews.get(f.key)
                if r:
                    st.markdown(f"{DECISION_ICONS[r['decision']]} **{r['decision']}** by {r['reviewer']} "
                                f"({r['created_at']}): {r['reason']}")
                    if r["evidence"] != f.evidence:
                        st.warning("The figures behind this flag have changed since it was reviewed.",
                                   icon=":material/update:")
                with st.expander("Review this flag" if not r else "Update review"):
                    with st.form(f"review_{app['id']}_{f.key}"):
                        decision = st.radio("Decision", rv.DECISIONS, horizontal=True, key=f"d_{f.key}")
                        reason = st.text_area("Reason *", key=f"r_{f.key}",
                                              placeholder="e.g. Confirmed signed contract with buyer; growth assumption plausible.")
                        if st.form_submit_button("Save review"):
                            errors = rv.validate_review(decision, reason, reviewer)
                            if errors:
                                for e in errors:
                                    st.error(e)
                            else:
                                rv.save_review(app["id"], f, decision, reason, reviewer)
                                st.rerun()

    shariah_referral_section(app, flags)
    st.divider()
    ai_section(app, company, statements, projections, flags)
    st.divider()

    with st.expander("Rule thresholds"):
        for name, text in rs.THRESHOLD_TEXT:
            st.markdown(f"- **{name}:** {text}")
    with st.expander("Audit trail: every review decision for this application"):
        hist = rv.review_history(app["id"])
        if hist.empty:
            st.caption("No decisions recorded yet.")
        else:
            st.dataframe(hist, hide_index=True, width="stretch")
    st.caption("Prototype limitation: reviewer names are typed, not authenticated. A real system would "
               "use the bank's user accounts and role-based access.")


# --------------------------------------------------------------------------
# Navigation: sidebar menu with sections and icons
# --------------------------------------------------------------------------
PAGES = {
    "Overview": [("Dashboard", dashboard_page, ":material/dashboard:", "dashboard")],
    "Applications": [
        ("New application", new_application_page, ":material/add_circle:", "new-application"),
        ("Saved applications", saved_applications_page, ":material/folder_open:", "applications"),
    ],
    "Analysis": [
        ("Financial statements", financial_statements_page, ":material/table_chart:", "financial-statements"),
        ("Projections", projections_page, ":material/trending_up:", "projections"),
        ("Risk review", risk_review_page, ":material/fact_check:", "risk-review"),
    ],
    "Reference": [("Contract guide", contract_guide_page, ":material/menu_book:", "contract-guide")],
}
# AMANAH_START_PAGE is only used by the automated tests to open a specific page.
start_page = os.getenv("AMANAH_START_PAGE", "dashboard")
navigation = st.navigation({
    section: [st.Page(fn, title=title, icon=icon, url_path=url, default=(url == start_page))
              for title, fn, icon, url in items]
    for section, items in PAGES.items()
})

with st.sidebar:
    with st.popover("Reset demo data", icon=":material/restart_alt:"):
        st.write("Deletes **everything** (including your own entries, reviews and AI drafts) "
                 "and reloads the 3 fictional demo companies.")
        if st.button("Yes, reset", type="primary"):
            reset()
            st.rerun()
    st.caption("**AMANAH Lite** · independent portfolio prototype · fictional data only · "
               "not affiliated with any bank or financial institution. "
               "Decision support only: no approvals, scores or Shariah rulings.")

navigation.run()
