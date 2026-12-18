from pathlib import Path
import sqlite3
import pandas as pd
import pytest

from src.build_processed import build_processed_tables
from src.ingest_excel import ingest_online_retail
from src.mapreduce_retail import run_mapreduce_retail


def test_end_to_end_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  db_file = tmp_path / "test_retail.db"
  excel_file = tmp_path / "sample_retail.xlsx"

  # Create a small fixture workbook with valid rows, a return row, and a missing CustomerID
  sample_df = pd.DataFrame([
      {
          "InvoiceNo": "599001",
          "StockCode": "SKU1",
          "Description": "Test Mug",
          "Quantity": 2,
          "InvoiceDate": pd.Timestamp("2026-11-01 10:00:00"),
          "UnitPrice": 10.50,
          "CustomerID": 12345.0,
          "Country": "United Kingdom",
      },
      {
          "InvoiceNo": "599002",
          "StockCode": "SKU2",
          "Description": "Test Lamp",
          "Quantity": 1,
          "InvoiceDate": pd.Timestamp("2026-11-02 12:30:00"),
          "UnitPrice": 25.00,
          "CustomerID": None,
          "Country": "France",
      },
      {
          "InvoiceNo": "C599003",
          "StockCode": "SKU1",
          "Description": "Test Mug",
          "Quantity": -1,
          "InvoiceDate": pd.Timestamp("2026-11-03 15:00:00"),
          "UnitPrice": 10.50,
          "CustomerID": 12345.0,
          "Country": "United Kingdom",
      },
  ])
  sample_df.to_excel(excel_file, sheet_name="Online Retail", index=False)

  monkeypatch.setenv("DB_PATH", str(db_file))

  ingest_online_retail(excel_path=excel_file, sheet_name="Online Retail")
  build_processed_tables()
  run_mapreduce_retail()

  with sqlite3.connect(db_file) as conn:
    raw_count = conn.execute(
        "SELECT COUNT(*) FROM raw_retail_transactions"
    ).fetchone()[0]
    uk_rev = conn.execute(
        "SELECT valid_gross_revenue FROM processed_country_sales WHERE country = 'United Kingdom'"
    ).fetchone()[0]
    mr_rows = conn.execute(
        "SELECT COUNT(*) FROM processed_mr_country_segments"
    ).fetchone()[0]

  assert raw_count == 3
  assert uk_rev == pytest.approx(21.0)
  assert mr_rows >= 2
