"""Saving and loading financial projections (database side)."""
from contextlib import closing

from database.connection import get_connection


def validate_projection(data: dict, last_actual_year: int | None) -> list[str]:
    errors = []
    year = data.get("year")
    if year is None:
        errors.append("Year is required.")
    elif last_actual_year is not None and year <= last_actual_year:
        errors.append(f"Projection year must be after the last actual year ({last_actual_year}).")
    elif year > 2100:
        errors.append("Year looks wrong.")
    if data.get("revenue") is None or data["revenue"] < 0:
        errors.append("Projected revenue is required and cannot be negative.")
    if data.get("expenses") is not None and data["expenses"] < 0:
        errors.append("Projected expenses cannot be negative.")
    if data.get("net_profit") is None:
        errors.append("Projected net profit is required (negative for a loss).")
    return errors


def save_projection(company_id: int, data: dict, last_actual_year: int | None, db_path=None) -> None:
    """Insert, or replace the projection for the same company + year."""
    errors = validate_projection(data, last_actual_year)
    if errors:
        raise ValueError("; ".join(errors))
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute(
                """INSERT INTO projections (company_id, year, revenue, expenses, net_profit, assumptions)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(company_id, year) DO UPDATE SET
                     revenue = excluded.revenue, expenses = excluded.expenses,
                     net_profit = excluded.net_profit, assumptions = excluded.assumptions""",
                (company_id, int(data["year"]), int(data["revenue"]),
                 None if data.get("expenses") is None else int(data["expenses"]),
                 int(data["net_profit"]), (data.get("assumptions") or "").strip() or None),
            )


def list_projections(company_id: int, db_path=None) -> list[dict]:
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute("SELECT * FROM projections WHERE company_id = ? ORDER BY year",
                            (company_id,)).fetchall()
    return [dict(r) for r in rows]


def delete_projection(company_id: int, year: int, db_path=None) -> None:
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute("DELETE FROM projections WHERE company_id = ? AND year = ?", (company_id, year))
