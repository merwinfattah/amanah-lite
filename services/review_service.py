"""Officer reviews of risk flags: an append-only audit trail.

Every decision is a new row; nothing is overwritten. The latest row per flag
is the current status, and the full history stays visible.
"""
from contextlib import closing

import pandas as pd

from database.connection import get_connection

DECISIONS = ["Accepted", "Needs follow-up", "Dismissed"]
MIN_REASON_LENGTH = 10


def validate_review(decision: str, reason: str, reviewer: str) -> list[str]:
    errors = []
    if decision not in DECISIONS:
        errors.append("Choose a decision.")
    if len((reason or "").strip()) < MIN_REASON_LENGTH:
        errors.append(f"Give a reason of at least {MIN_REASON_LENGTH} characters. "
                      "Every decision on a flag must be explained.")
    if not (reviewer or "").strip():
        errors.append("Enter the reviewer's name.")
    return errors


def save_review(application_id: int, flag, decision: str, reason: str, reviewer: str, db_path=None) -> None:
    errors = validate_review(decision, reason, reviewer)
    if errors:
        raise ValueError("; ".join(errors))
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute(
                """INSERT INTO flag_reviews
                   (application_id, flag_key, flag_title, severity, evidence, decision, reason, reviewer)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (application_id, flag.key, flag.title, flag.severity, flag.evidence,
                 decision, reason.strip(), reviewer.strip()),
            )


def latest_reviews(application_id: int, db_path=None) -> dict:
    """{flag_key: latest review row} for an application."""
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            """SELECT * FROM flag_reviews WHERE application_id = ?
               ORDER BY id""", (application_id,)).fetchall()
    latest = {}
    for r in rows:
        latest[r["flag_key"]] = dict(r)
    return latest


def review_history(application_id: int, db_path=None) -> pd.DataFrame:
    with closing(get_connection(db_path)) as conn:
        return pd.read_sql_query(
            """SELECT created_at AS "Time", reviewer AS "Reviewer", flag_title AS "Flag",
                      severity AS "Severity", decision AS "Decision", reason AS "Reason",
                      evidence AS "Evidence at the time"
               FROM flag_reviews WHERE application_id = ? ORDER BY id DESC""",
            conn, params=(application_id,))


def list_applications_with_company(db_path=None) -> list[dict]:
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            """SELECT fa.*, c.name AS company_name, c.business_description, c.industry
               FROM financing_applications fa JOIN companies c ON c.id = fa.company_id
               ORDER BY fa.id""").fetchall()
    return [dict(r) for r in rows]
