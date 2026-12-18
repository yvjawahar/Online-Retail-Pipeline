from collections import defaultdict
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from typing import Iterable


def get_db_path() -> Path:
  return Path(os.getenv("DB_PATH", "data/project.db"))


def map_transaction(row: tuple) -> Iterable[tuple[tuple[str, str], dict]]:
  """Map: emit ((country, segment), metrics) from one raw transaction row."""
  invoice_no, quantity, unit_price, customer_id, country = row
  line_total = float(quantity) * float(unit_price)
  is_return_or_adj = (quantity <= 0) or (unit_price <= 0)
  customer_type = "known_customer" if customer_id is not None else "missing_id"

  # Primary emission: country + customer identification state
  yield (
      (country, customer_type),
      {
          "invoice_no": invoice_no,
          "positive_rev": line_total if not is_return_or_adj else 0.0,
          "negative_or_zero_val": line_total if is_return_or_adj else 0.0,
          "units": int(quantity) if not is_return_or_adj else 0,
      },
  )


def reduce_country_segment(
    key: tuple[str, str], records: list[dict]
) -> tuple:
  """Reduce: aggregate metrics per (country, customer_type)."""
  country, customer_type = key
  invoices = {r["invoice_no"] for r in records}
  pos_rev = sum(r["positive_rev"] for r in records)
  neg_val = sum(r["negative_or_zero_val"] for r in records)
  units = sum(r["units"] for r in records)

  return (
      country,
      customer_type,
      len(invoices),
      units,
      round(pos_rev, 2),
      round(neg_val, 2),
  )


def run_mapreduce_retail() -> None:
  db_path = get_db_path()
  if not db_path.exists():
    raise FileNotFoundError(
        f"Database not found at {db_path}. Run src/ingest_excel.py first."
    )

  with closing(sqlite3.connect(db_path)) as conn:
    with conn:
      raw_rows = conn.execute("""
                SELECT invoice_no, quantity, unit_price, customer_id, country
                FROM raw_retail_transactions
                """).fetchall()

      grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
      for row in raw_rows:
        for emit_key, metric_val in map_transaction(row):
          grouped[emit_key].append(metric_val)

      reduced_rows = [
          reduce_country_segment(key, vals)
          for key, vals in sorted(grouped.items())
      ]

      conn.execute("DROP TABLE IF EXISTS processed_mr_country_segments;")
      conn.execute("""
                CREATE TABLE processed_mr_country_segments (
                    country TEXT NOT NULL,
                    customer_type TEXT NOT NULL,
                    unique_invoices INTEGER NOT NULL,
                    valid_units INTEGER NOT NULL,
                    valid_revenue REAL NOT NULL,
                    non_positive_impact REAL NOT NULL,
                    PRIMARY KEY (country, customer_type)
                )
                """)
      conn.executemany(
          """
                INSERT INTO processed_mr_country_segments (
                    country, customer_type, unique_invoices,
                    valid_units, valid_revenue, non_positive_impact
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
          reduced_rows,
      )

      row_count = conn.execute(
          "SELECT COUNT(*) FROM processed_mr_country_segments"
      ).fetchone()[0]
      print(f"Built processed_mr_country_segments ({row_count} rows)")


if __name__ == "__main__":
  run_mapreduce_retail()
