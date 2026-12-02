"""AMANAH Lite — Streamlit entry point. Run with:  streamlit run app.py"""
from datetime import date

import streamlit as st

from database.connection import init_db
from services import company_service as cs
from services import financial_service as fs
from services import statement_service as ss
from seed_demo_data import seed
import charts

st.set_page_config(page_title="AMANAH Lite", page_icon="🏦", layout="wide")
init_db()

st.title("AMANAH Lite")
st.caption(
    "Contract-aware financing analysis assistant · Independent portfolio prototype · "
    "Fictional data only · Not affiliated with Bank Syariah Indonesia"
)

page = st.sidebar.radio("Menu", ["Dashboard", "New application", "Saved applications", "Financial statements"])

if not ss.list_companies():
    st.sidebar.divider()
    if st.sidebar.button("Load fictional demo data"):
        seed()
        st.rerun()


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
                f"{cs.format_idr(requested_amount)} via {akad}."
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
        cov = fs.repayment_coverage(latest_s["net_profit"], ob)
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
        cov = fs.repayment_coverage(latest["net_profit"], ob)
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Application #{a['id']} · {a['akad']}", cs.format_idr(a["requested_amount"]),
                  help=f"Tenor {a['tenor_months']} months")
        c2.metric("Est. annual obligation", cs.format_idr(ob.value) if ob.available else "n/a", help=ob.note)
        c3.metric(f"Coverage ({latest['year']} profit)", _fmt(cov, "x"), help=fs.REPAYMENT_INFO["formula"])
        if not cov.available:
            st.caption(f"Coverage not available: {cov.note}")
    st.caption("Decision support only. Coverage is an indicator for the financing officer, not an approval.")


if page == "Dashboard":
    dashboard_page()
elif page == "New application":
    new_application_page()
elif page == "Saved applications":
    saved_applications_page()
else:
    financial_statements_page()
