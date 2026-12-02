"""Company and financing application logic: validation, saving, listing."""
from contextlib import closing
from datetime import date

import pandas as pd

from database.connection import get_connection

AKAD_OPTIONS = ["Murabahah", "Musyarakah", "Mudharabah", "Ijarah"]
ASSET_BASED_AKAD = {"Murabahah", "Ijarah"}        # tied to a specific asset
PROFIT_SHARING_AKAD = {"Musyarakah", "Mudharabah"}  # bank shares in business results

AKAD_DESCRIPTIONS = {
    "Murabahah": "Sale of a specific asset at cost plus an agreed margin, paid in instalments.",
    "Musyarakah": "Partnership: bank and customer both contribute capital and share profit by an agreed ratio.",
    "Mudharabah": "Bank provides capital, customer manages the business; profit shared by an agreed ratio.",
    "Ijarah": "Lease of a specific asset for an agreed rental fee (ujrah).",
}

INDUSTRIES = [
    "Trading / Retail",
    "Food & Beverage",
    "Manufacturing",
    "Agriculture & Fisheries",
    "Construction",
    "Transportation & Logistics",
    "Services",
    "Healthcare",
    "Education",
    "Other",
]


def _text(value) -> str:
    return (value or "").strip()


def validate_application(data: dict) -> list[str]:
    """Return a list of human-readable errors. Empty list = valid."""
    errors = []
    this_year = date.today().year

    if not _text(data.get("company_name")):
        errors.append("Company name is required.")
    if data.get("industry") not in INDUSTRIES:
        errors.append("Please choose an industry.")

    year = data.get("year_established")
    if year is None or not (1900 <= year <= this_year):
        errors.append(f"Year established must be between 1900 and {this_year}.")

    amount = data.get("requested_amount")
    if amount is None or amount <= 0:
        errors.append("Requested financing amount must be greater than zero.")

    akad = data.get("akad")
    if akad not in AKAD_OPTIONS:
        errors.append("Please choose a financing structure (akad).")

    if not _text(data.get("purpose")):
        errors.append("Purpose of financing is required.")

    tenor = data.get("tenor_months")
    if tenor is None or not (1 <= tenor <= 360):
        errors.append("Tenor must be between 1 and 360 months.")

    if akad in ASSET_BASED_AKAD and not _text(data.get("asset_description")):
        errors.append(f"{akad} is tied to a specific asset. Please describe the asset.")

    if akad in PROFIT_SHARING_AKAD:
        nisbah = data.get("bank_nisbah_pct")
        if nisbah is None or not (0 < nisbah < 100):
            errors.append("Bank profit-sharing ratio (nisbah) must be between 0 and 100%.")
    elif akad in ASSET_BASED_AKAD:
        margin = data.get("expected_margin_pct")
        if margin is None or not (0 < margin <= 50):
            errors.append("Expected annual margin / ujrah must be between 0 and 50%.")

    return errors


def create_application(data: dict, db_path=None) -> int:
    """Save company + financing application in one transaction. Returns the application id."""
    errors = validate_application(data)
    if errors:
        raise ValueError("; ".join(errors))

    akad = data["akad"]
    # Store only the pricing field that belongs to this akad.
    nisbah = data.get("bank_nisbah_pct") if akad in PROFIT_SHARING_AKAD else None
    margin = data.get("expected_margin_pct") if akad in ASSET_BASED_AKAD else None

    with closing(get_connection(db_path)) as conn:
        with conn:  # commits on success, rolls back on error
            cur = conn.execute(
                """INSERT INTO companies (name, industry, year_established, business_description)
                   VALUES (?, ?, ?, ?)""",
                (
                    _text(data["company_name"]),
                    data["industry"],
                    int(data["year_established"]),
                    _text(data.get("business_description")),
                ),
            )
            company_id = cur.lastrowid
            cur = conn.execute(
                """INSERT INTO financing_applications
                   (company_id, requested_amount, akad, purpose, asset_description,
                    tenor_months, expected_margin_pct, bank_nisbah_pct)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    company_id,
                    int(data["requested_amount"]),
                    akad,
                    _text(data["purpose"]),
                    _text(data.get("asset_description")) or None,
                    int(data["tenor_months"]),
                    margin,
                    nisbah,
                ),
            )
            return cur.lastrowid


def list_applications(db_path=None) -> pd.DataFrame:
    """All applications with their company details, newest first."""
    query = """
        SELECT fa.id              AS application_id,
               c.name             AS company,
               c.industry,
               c.year_established,
               fa.akad,
               fa.requested_amount,
               fa.tenor_months,
               fa.expected_margin_pct,
               fa.bank_nisbah_pct,
               fa.purpose,
               fa.asset_description,
               fa.status,
               fa.created_at
        FROM financing_applications fa
        JOIN companies c ON c.id = fa.company_id
        ORDER BY fa.id DESC
    """
    with closing(get_connection(db_path)) as conn:
        return pd.read_sql_query(query, conn)


def format_idr(amount) -> str:
    """12500000 -> 'Rp 12.500.000' (Indonesian thousand separator)."""
    if amount is None or pd.isna(amount):
        return "-"
    return "Rp " + f"{int(amount):,}".replace(",", ".")


def format_idr_short(amount) -> str:
    """Compact Indonesian format: 2_600_000_000 -> 'Rp 2,60 M' (miliar), 450_000_000 -> 'Rp 450 jt' (juta)."""
    if amount is None or pd.isna(amount):
        return "-"
    sign = "-" if amount < 0 else ""
    a = abs(amount)
    if a >= 1_000_000_000:
        return f"{sign}Rp {a / 1_000_000_000:.2f} M".replace(".", ",")
    if a >= 1_000_000:
        return f"{sign}Rp {a / 1_000_000:,.0f} jt".replace(",", ".")
    return sign + format_idr(a)
