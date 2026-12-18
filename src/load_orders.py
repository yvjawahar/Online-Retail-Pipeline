from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3


def get_db_path() -> Path:
  db_path = Path(os.getenv("DB_PATH", "data/project.db"))
  db_path.parent.mkdir(parents=True, exist_ok=True)
  return db_path


def load_complex_orders() -> None:
  orders = [
      {
          "order_id": "ord_1001",
          "customer_email": "Alice@Example.com",
          "created_at": "2026-11-02T09:15:00Z",
          "amount_cents": 12999,
          "currency": "USD",
          "status": "fulfilled",
          "meta": {
              "channel": "web",
              "coupon": "AUTUMN15",
              "items": [
                  {"sku": "KB-01", "qty": 1, "unit_cents": 8999},
                  {"sku": "MS-04", "qty": 1, "unit_cents": 4000},
              ],
          },
      },
      {
          "order_id": "ord_1002",
          "customer_email": None,
          "created_at": "2026-11-03T14:20:00Z",
          "amount_cents": 6400,
          "currency": "USD",
          "status": "refunded",
          "meta": {
              "channel": "mobile",
              "coupon": None,
              "items": [{"sku": "HD-09", "qty": 1, "unit_cents": 6400}],
          },
      },
      {
          "order_id": "ord_1003",
          "customer_email": "bob@example.com",
          "created_at": "2026-11-05T18:45:00Z",
          "amount_cents": 24000,
          "currency": "USD",
          "status": "paid",
          "meta": {
              "channel": "web",
              "coupon": "AUTUMN15",
              "items": [{"sku": "MN-27", "qty": 2, "unit_cents": 12000}],
          },
      },
      {
          "order_id": "ord_1004",
          "customer_email": "  CAROL@example.com ",
          "created_at": "2026-11-08T11:05:00Z",
          "amount_cents": 4500,
          "currency": "EUR",
          "status": "fulfilled",
          "meta": {
              "channel": "mobile",
              "coupon": "VIP10",
              "items": [{"sku": "CB-02", "qty": 3, "unit_cents": 1500}],
          },
      },
      {
          "order_id": "ord_1005",
          "customer_email": "alice@example.com",
          "created_at": "2026-11-12T16:30:00Z",
          "amount_cents": 8999,
          "currency": "USD",
          "status": "fulfilled",
          "meta": {
              "channel": "web",
              "coupon": None,
              "items": [{"sku": "KB-01", "qty": 1, "unit_cents": 8999}],
          },
      },
      {
          "order_id": "ord_1006",
          "customer_email": "dave@example.com",
          "created_at": "2026-11-15T08:10:00Z",
          "amount_cents": 3200,
          "currency": "USD",
          "status": "cancelled",
          "meta": {
              "channel": "partner",
              "coupon": None,
              "items": [{"sku": "MS-04", "qty": 1, "unit_cents": 3200}],
          },
      },
  ]

  upsert_sql = """
    INSERT INTO raw_orders (
        order_id, customer_email, created_at, amount_cents, currency, status, meta_json
    )
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(order_id) DO UPDATE SET
        customer_email = excluded.customer_email,
        created_at = excluded.created_at,
        amount_cents = excluded.amount_cents,
        currency = excluded.currency,
        status = excluded.status,
        meta_json = excluded.meta_json
    """

  payloads = [
      (
          o["order_id"],
          o["customer_email"],
          o["created_at"],
          o["amount_cents"],
          o["currency"],
          o["status"],
          json.dumps(o["meta"]),
      )
      for o in orders
  ]

  with closing(sqlite3.connect(get_db_path())) as conn:
    with conn:
      conn.execute("""
                CREATE TABLE IF NOT EXISTS raw_orders (
                    order_id TEXT PRIMARY KEY,
                    customer_email TEXT,
                    created_at TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL,
                    meta_json TEXT NOT NULL
                )
                """)
      conn.executemany(upsert_sql, payloads)

    count = conn.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]
    print(f"Loaded/updated {len(payloads)} records. Total rows in raw_orders: {count}")


if __name__ == "__main__":
  load_complex_orders()
