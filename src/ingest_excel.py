from contextlib import closing
import os
from pathlib import Path
import sqlite3
import pandas as pd


def get_db_path() -> Path:
  db_path = Path(os.getenv("DB_PATH", "data/project.db"))
  db_path.parent.mkdir(parents=True, exist_ok=True)
  return db_path


def ingest_online_retail(
    excel_path: Path = Path("Online Retail.xlsx"),
    sheet_name: str = "Online Retail",
) -> None:
  db_path = get_db_path()
  if not excel_path.exists():
    raise FileNotFoundError(f"Excel file not found at {excel_path}")

  xls = pd.ExcelFile(excel_path)
  if sheet_name not in xls.sheet_names:
    raise ValueError(
        f"Sheet '{sheet_name}' not found. Available sheets: {xls.sheet_names}"
    )

  df = pd.read_excel(xls, sheet_name=sheet_name)

  # Normalize column types for SQLite ingestion
  df["InvoiceNo"] = df["InvoiceNo"].astype(str).str.strip()
  df["StockCode"] = df["StockCode"].astype(str).str.strip()
  df["Description"] = df["Description"].where(
      df["Description"].notna(), None
  )
  df["Description"] = df["Description"].apply(
      lambda v: v.strip() if isinstance(v, str) else v
  )
  df["Quantity"] = pd.to_numeric(df["Quantity"], errors="raise").astype(int)
  df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"]).dt.strftime(
      "%Y-%m-%d %H:%M:%S"
  )
  df["UnitPrice"] = pd.to_numeric(df["UnitPrice"], errors="raise").astype(float)
  df["CustomerID"] = df["CustomerID"].apply(
      lambda v: int(v) if pd.notna(v) else None
  )
  df["Country"] = df["Country"].astype(str).str.strip()

  rows = list(
      zip(
          df["InvoiceNo"],
          df["StockCode"],
          df["Description"],
          df["Quantity"],
          df["InvoiceDate"],
          df["UnitPrice"],
          df["CustomerID"],
          df["Country"],
      )
  )

  with closing(sqlite3.connect(db_path)) as conn:
    with conn:
      conn.execute("DROP TABLE IF EXISTS raw_retail_transactions;")
      conn.execute("""
                CREATE TABLE raw_retail_transactions (
                    row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_no TEXT NOT NULL,
                    stock_code TEXT NOT NULL,
                    description TEXT,
                    quantity INTEGER NOT NULL,
                    invoice_date TEXT NOT NULL,
                    unit_price REAL NOT NULL,
                    customer_id INTEGER,
                    country TEXT NOT NULL
                )
                """)
      conn.executemany(
          """
                INSERT INTO raw_retail_transactions (
                    invoice_no, stock_code, description, quantity,
                    invoice_date, unit_price, customer_id, country
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
          rows,
      )

    total_rows = conn.execute(
        "SELECT COUNT(*) FROM raw_retail_transactions"
    ).fetchone()[0]
    print(f"Loaded {total_rows} rows into {db_path} (table: raw_retail_transactions)")


if __name__ == "__main__":
  ingest_online_retail()
