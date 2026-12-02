"""Saving and loading financial statements (database side)."""
from contextlib import closing
from datetime import date

from database.connection import get_connection

STATEMENT_FIELDS = [
    "revenue", "cogs", "operating_expenses", "net_profit",
    "current_assets", "current_liabilities", "total_assets", "total_liabilities", "equity",
]
NON_NEGATIVE_FIELDS = [
    "revenue", "cogs", "operating_expenses",
    "current_assets", "current_liabilities", "total_assets", "total_liabilities",
]  # net_profit and equity may legitimately be negative


def validate_statement(data: dict) -> list[str]:
    errors = []
    this_year = date.today().year
    year = data.get("year")
    if year is None or not (1990 <= year <= this_year):
        errors.append(f"Year must be between 1990 and {this_year}.")
    if data.get("revenue") is None:
        errors.append("Revenue is required.")
    if data.get("net_profit") is None:
        errors.append("Net profit is required (enter a negative number for a loss).")
    for f in NON_NEGATIVE_FIELDS:
        if data.get(f) is not None and data[f] < 0:
            errors.append(f"{f.replace('_', ' ').capitalize()} cannot be negative.")
    ca, ta = data.get("current_assets"), data.get("total_assets")
    if ca is not None and ta is not None and ca > ta:
        errors.append("Current assets cannot be larger than total assets.")
    return errors


def save_statement(company_id: int, data: dict, db_path=None) -> None:
    """Insert, or replace the existing statement for the same company + year."""
    errors = validate_statement(data)
    if errors:
        raise ValueError("; ".join(errors))
    values = [None if data.get(f) is None else int(data[f]) for f in STATEMENT_FIELDS]
    cols = ", ".join(STATEMENT_FIELDS)
    placeholders = ", ".join("?" for _ in STATEMENT_FIELDS)
    updates = ", ".join(f"{f} = excluded.{f}" for f in STATEMENT_FIELDS)
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute(
                f"""INSERT INTO financial_statements (company_id, year, {cols})
                    VALUES (?, ?, {placeholders})
                    ON CONFLICT(company_id, year) DO UPDATE SET {updates}""",
                [company_id, int(data["year"]), *values],
            )


def list_statements(company_id: int, db_path=None) -> list[dict]:
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            "SELECT * FROM financial_statements WHERE company_id = ? ORDER BY year",
            (company_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_statement(company_id: int, year: int, db_path=None) -> None:
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute("DELETE FROM financial_statements WHERE company_id = ? AND year = ?",
                         (company_id, year))


def list_companies(db_path=None) -> list[dict]:
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute("SELECT id, name, industry FROM companies ORDER BY name").fetchall()
    return [dict(r) for r in rows]


def list_company_applications(company_id: int, db_path=None) -> list[dict]:
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            "SELECT * FROM financing_applications WHERE company_id = ? ORDER BY id",
            (company_id,),
        ).fetchall()
    return [dict(r) for r in rows]
