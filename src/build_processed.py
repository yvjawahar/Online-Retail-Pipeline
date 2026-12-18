from contextlib import closing
import os
from pathlib import Path
import sqlite3


def get_db_path() -> Path:
  return Path(os.getenv("DB_PATH", "data/project.db"))


PROCESSED_TABLES = {
    "processed_country_sales": """
        CREATE TABLE processed_country_sales AS
        SELECT
            country,
            COUNT(*) AS valid_line_items,
            COUNT(DISTINCT invoice_no) AS unique_invoices,
            COUNT(DISTINCT customer_id) AS known_customers,
            SUM(quantity) AS total_units_sold,
            ROUND(SUM(quantity * unit_price), 2) AS valid_gross_revenue,
            ROUND(AVG(quantity * unit_price), 2) AS avg_line_value
        FROM raw_retail_transactions
        WHERE quantity > 0 AND unit_price > 0
        GROUP BY country
        ORDER BY valid_gross_revenue DESC
    """,
    "processed_monthly_sales": """
        CREATE TABLE processed_monthly_sales AS
        SELECT
            SUBSTR(invoice_date, 1, 7) AS year_month,
            COUNT(DISTINCT invoice_no) AS invoices_count,
            COUNT(DISTINCT customer_id) AS active_customers,
            SUM(quantity) AS units_sold,
            ROUND(SUM(quantity * unit_price), 2) AS gross_revenue
        FROM raw_retail_transactions
        WHERE quantity > 0 AND unit_price > 0
        GROUP BY year_month
        ORDER BY year_month
    """,
    "processed_top_skus": """
        CREATE TABLE processed_top_skus AS
        SELECT
            stock_code,
            MAX(COALESCE(description, '[NO_DESCRIPTION]')) AS sample_description,
            SUM(quantity) AS units_sold,
            COUNT(DISTINCT invoice_no) AS invoices_count,
            ROUND(SUM(quantity * unit_price), 2) AS gross_revenue
        FROM raw_retail_transactions
        WHERE quantity > 0 AND unit_price > 0
        GROUP BY stock_code
        ORDER BY gross_revenue DESC
    """,
}


def build_processed_tables() -> None:
  db_path = get_db_path()
  if not db_path.exists():
    raise FileNotFoundError(
        f"Database not found at {db_path}. Run src/ingest_excel.py first."
    )

  with closing(sqlite3.connect(db_path)) as conn:
    with conn:
      for table_name, create_sql in PROCESSED_TABLES.items():
        conn.execute(f"DROP TABLE IF EXISTS {table_name};")
        conn.execute(create_sql)
        count = conn.execute(
            f"SELECT COUNT(*) FROM {table_name}"
        ).fetchone()[0]
        print(f"Built {table_name} ({count} rows)")


if __name__ == "__main__":
  build_processed_tables()
