from collections import defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from typing import Iterable

COMPLETED_STATUSES = {"paid", "fulfilled"}


def get_db_path() -> Path:
  return Path(os.getenv("DB_PATH", "data/project.db"))


def map_order_items(row: tuple) -> Iterable[tuple[tuple[str, str], dict]]:
  """Map: emit ((channel, sku), metric_dict) pairs from one raw_orders row."""
  order_id, status, currency, meta_json = row

  try:
    meta = json.loads(meta_json) if meta_json else {}
  except json.JSONDecodeError:
    meta = {}

  channel = str(meta.get("channel") or "unknown").strip().lower()
  items = meta.get("items")
  if not isinstance(items, list):
    items = []

  is_completed = status in COMPLETED_STATUSES

  for item in items:
    if not isinstance(item, dict):
      continue
    sku = str(item.get("sku") or "UNKNOWN").strip().upper()
    qty = int(item.get("qty") or 0)
    unit_cents = int(item.get("unit_cents") or 0)
    line_cents = qty * unit_cents

    yield (
        (channel, sku),
        {
            "order_id": order_id,
            "currency": currency,
            "completed_units": qty if is_completed else 0,
            "lost_units": qty if not is_completed else 0,
            "net_cents": line_cents if is_completed else 0,
        },
    )


def reduce_channel_sku(
    key: tuple[str, str], records: list[dict]
) -> tuple:
  """Reduce: aggregate all values for one (channel, sku) key into a summary row."""
  channel, sku = key
  distinct_orders = {r["order_id"] for r in records}
  currencies = ",".join(
      sorted({str(r["currency"]) for r in records if r["currency"]})
  )
  completed_units = sum(r["completed_units"] for r in records)
  lost_units = sum(r["lost_units"] for r in records)
  net_cents = sum(r["net_cents"] for r in records)

  return (
      channel,
      sku,
      currencies,
      len(distinct_orders),
      completed_units,
      lost_units,
      round(net_cents / 100.0, 2),
  )


def run_mapreduce_metrics() -> None:
  db_path = get_db_path()
  if not db_path.exists():
    raise FileNotFoundError(
        f"Database not found at {db_path}. Run src/load_orders.py first."
    )

  with closing(sqlite3.connect(db_path)) as conn:
    with conn:
      raw_rows = conn.execute(
          "SELECT order_id, status, currency, meta_json FROM raw_orders"
      ).fetchall()

      grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
      for row in raw_rows:
        for emit_key, metric_val in map_order_items(row):
          grouped[emit_key].append(metric_val)

      reduced_rows = [
          reduce_channel_sku(key, vals) for key, vals in sorted(grouped.items())
      ]

      conn.execute("DROP TABLE IF EXISTS processed_item_channel_summary;")
      conn.execute("""
                CREATE TABLE processed_item_channel_summary (
                    channel TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    currencies TEXT NOT NULL,
                    order_count INTEGER NOT NULL,
                    completed_units INTEGER NOT NULL,
                    lost_units INTEGER NOT NULL,
                    net_item_revenue_major REAL NOT NULL,
                    PRIMARY KEY (channel, sku)
                )
                """)
      conn.executemany(
          """
                INSERT INTO processed_item_channel_summary (
                    channel,
                    sku,
                    currencies,
                    order_count,
                    completed_units,
                    lost_units,
                    net_item_revenue_major
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
          reduced_rows,
      )

      row_count = conn.execute(
          "SELECT COUNT(*) FROM processed_item_channel_summary"
      ).fetchone()[0]
      print(f"Built processed_item_channel_summary ({row_count} rows)")


if __name__ == "__main__":
  run_mapreduce_metrics()
