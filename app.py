"""AMANAH Lite — Streamlit entry point. Run with:  streamlit run app.py"""
from datetime import date

import streamlit as st

from database.connection import init_db
from services import company_service as cs

st.set_page_config(page_title="AMANAH Lite", page_icon="🏦", layout="wide")
init_db()

st.title("AMANAH Lite")
st.caption(
    "Contract-aware financing analysis assistant · Independent portfolio prototype · "
    "Fictional data only · Not affiliated with Bank Syariah Indonesia"
)

page = st.sidebar.radio("Menu", ["New application", "Saved applications"])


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


if page == "New application":
    new_application_page()
else:
    saved_applications_page()
