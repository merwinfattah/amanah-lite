"""Load 3 fictional demo companies. Run:  python seed_demo_data.py
Does nothing if the database already has companies.

All companies and figures are FICTIONAL, made up for demonstration.
"""
from contextlib import closing

from database.connection import get_connection, init_db
from services.company_service import create_application
from services.projection_service import save_projection
from services.statement_service import save_statement

DEMO = [
    {   # Healthy: steady growth, good liquidity, coverage comfortable
        "application": {
            "company_name": "CV Berkah Logistik (fictional)",
            "industry": "Transportation & Logistics", "year_established": 2016,
            "business_description": "Regional delivery service for retailers in Central Java.",
            "requested_amount": 450_000_000, "akad": "Murabahah",
            "purpose": "Buy one additional box truck to serve two new retail clients.",
            "asset_description": "1 unit box truck, new", "tenor_months": 36,
            "expected_margin_pct": 10.0, "bank_nisbah_pct": None,
        },
        "statements": [
            dict(year=2023, revenue=2_100_000_000, cogs=1_350_000_000, operating_expenses=480_000_000, net_profit=210_000_000,
                 current_assets=620_000_000, current_liabilities=340_000_000, total_assets=1_500_000_000, total_liabilities=600_000_000, equity=900_000_000),
            dict(year=2024, revenue=2_350_000_000, cogs=1_500_000_000, operating_expenses=520_000_000, net_profit=250_000_000,
                 current_assets=700_000_000, current_liabilities=360_000_000, total_assets=1_650_000_000, total_liabilities=600_000_000, equity=1_050_000_000),
            dict(year=2025, revenue=2_600_000_000, cogs=1_650_000_000, operating_expenses=560_000_000, net_profit=300_000_000,
                 current_assets=780_000_000, current_liabilities=380_000_000, total_assets=1_800_000_000, total_liabilities=560_000_000, equity=1_240_000_000),
        ],
        "projections": [  # realistic: continues its own trend
            dict(year=2026, revenue=2_900_000_000, expenses=2_550_000_000, net_profit=330_000_000,
                 assumptions="Two new retail clients already signed; one extra truck."),
            dict(year=2027, revenue=3_200_000_000, expenses=2_810_000_000, net_profit=360_000_000,
                 assumptions="Organic growth in line with previous years."),
        ],
    },
    {   # Weak liquidity and high leverage, falling margins
        "application": {
            "company_name": "PT Sinar Halal Foods (fictional)",
            "industry": "Food & Beverage", "year_established": 2019,
            "business_description": "Frozen halal snack producer supplying minimarkets.",
            "requested_amount": 1_200_000_000, "akad": "Musyarakah",
            "purpose": "Working capital to fulfil a large new minimarket contract.",
            "asset_description": "", "tenor_months": 24,
            "expected_margin_pct": None, "bank_nisbah_pct": 35.0,
        },
        "statements": [
            dict(year=2023, revenue=3_800_000_000, cogs=2_900_000_000, operating_expenses=650_000_000, net_profit=160_000_000,
                 current_assets=900_000_000, current_liabilities=850_000_000, total_assets=2_400_000_000, total_liabilities=1_500_000_000, equity=900_000_000),
            dict(year=2024, revenue=4_000_000_000, cogs=3_150_000_000, operating_expenses=720_000_000, net_profit=90_000_000,
                 current_assets=950_000_000, current_liabilities=1_050_000_000, total_assets=2_600_000_000, total_liabilities=1_750_000_000, equity=850_000_000),
            dict(year=2025, revenue=3_900_000_000, cogs=3_150_000_000, operating_expenses=740_000_000, net_profit=10_000_000,
                 current_assets=880_000_000, current_liabilities=1_200_000_000, total_assets=2_650_000_000, total_liabilities=1_950_000_000, equity=700_000_000),
        ],
        "projections": [  # aggressive turnaround story
            dict(year=2026, revenue=5_300_000_000, expenses=4_700_000_000, net_profit=480_000_000,
                 assumptions="New minimarket chain contract adds about Rp 1,4 M of sales."),
            dict(year=2027, revenue=6_200_000_000, expenses=5_600_000_000, net_profit=520_000_000,
                 assumptions="Contract expands to two more provinces."),
        ],
    },
    {   # Small, short history: only 2 years; projections (Day 4) will be aggressive
        "application": {
            "company_name": "UD Tani Makmur (fictional)",
            "industry": "Agriculture & Fisheries", "year_established": 2022,
            "business_description": "Hydroponic vegetable farm selling to restaurants in Bandung.",
            "requested_amount": 600_000_000, "akad": "Ijarah",
            "purpose": "Lease greenhouse equipment to triple growing capacity.",
            "asset_description": "Greenhouse structure and hydroponic system", "tenor_months": 48,
            "expected_margin_pct": 11.0, "bank_nisbah_pct": None,
        },
        "statements": [
            dict(year=2024, revenue=520_000_000, cogs=300_000_000, operating_expenses=150_000_000, net_profit=55_000_000,
                 current_assets=140_000_000, current_liabilities=90_000_000, total_assets=480_000_000, total_liabilities=180_000_000, equity=300_000_000),
            dict(year=2025, revenue=610_000_000, cogs=350_000_000, operating_expenses=170_000_000, net_profit=70_000_000,
                 current_assets=170_000_000, current_liabilities=100_000_000, total_assets=530_000_000, total_liabilities=160_000_000, equity=370_000_000),
        ],
        "projections": [  # very aggressive: capacity triples
            dict(year=2026, revenue=1_500_000_000, expenses=1_150_000_000, net_profit=300_000_000,
                 assumptions="Leased greenhouse triples capacity; all output sold to existing restaurant buyers."),
            dict(year=2027, revenue=1_900_000_000, expenses=1_450_000_000, net_profit=380_000_000,
                 assumptions="Add hotel buyers in Bandung."),
        ],
    },
]


def reset(db_path=None) -> None:
    """Delete ALL data (companies, applications, statements, projections, reviews, AI logs) and reload the demo."""
    init_db(db_path)
    with closing(get_connection(db_path)) as conn:
        with conn:
            for table in ("ai_logs", "flag_reviews", "projections", "financial_statements",
                          "financing_applications", "companies"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM sqlite_sequence")  # restart ids at 1
    seed(db_path)


def seed(db_path=None) -> bool:
    """Returns True if demo data was loaded, False if the database already had data."""
    init_db(db_path)
    with closing(get_connection(db_path)) as conn:
        if conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] > 0:
            return False
    for item in DEMO:
        app_id = create_application(item["application"], db_path=db_path)
        with closing(get_connection(db_path)) as conn:
            company_id = conn.execute(
                "SELECT company_id FROM financing_applications WHERE id = ?", (app_id,)
            ).fetchone()[0]
        for s in item["statements"]:
            save_statement(company_id, s, db_path=db_path)
        last_actual = max(s["year"] for s in item["statements"])
        for p in item["projections"]:
            save_projection(company_id, p, last_actual, db_path=db_path)
    return True


if __name__ == "__main__":
    print("Demo data loaded." if seed() else "Database already has data; nothing changed.")
