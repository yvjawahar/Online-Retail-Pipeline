from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import sqlite3
import sys

import pandas as pd

from src.build_processed import build_processed_tables
from src.ingest_excel import ingest_online_retail
from src.mapreduce_retail import run_mapreduce_retail

REQUIRED_COLUMNS = {
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
}


def get_db_path() -> Path:
  return Path(os.getenv("DB_PATH", "data/project.db"))


def get_excel_path() -> Path:
  return Path(os.getenv("EXCEL_PATH", "data/Online Retail.xlsx"))


def get_sheet_name() -> str:
  return os.getenv("EXCEL_SHEET", "Online Retail")


def configure_logging() -> None:
  log_dir = Path("logs")
  log_dir.mkdir(parents=True, exist_ok=True)
  log_file = log_dir / "pipeline.log"

  logging.basicConfig(
      level=logging.INFO,
      format="%(asctime)s [%(levelname)s] %(message)s",
      force=True,
      handlers=[
          logging.FileHandler(log_file, encoding="utf-8"),
          logging.StreamHandler(sys.stdout),
      ],
  )


def validate_input_file(excel_path: Path, sheet_name: str) -> None:
  """Raise ValueError if the input file is missing, empty, or structurally invalid."""
  if not excel_path.exists():
    raise ValueError(f"Input file did not arrive: {excel_path}")

  if excel_path.stat().st_size == 0:
    raise ValueError(f"Input file is empty (0 bytes): {excel_path}")

  try:
    with pd.ExcelFile(excel_path) as xls:
      if sheet_name not in xls.sheet_names:
        raise ValueError(
            f"Sheet '{sheet_name}' missing in {excel_path}. Found sheets:"
            f" {xls.sheet_names}"
        )

      df = pd.read_excel(xls, sheet_name=sheet_name)
  except ValueError:
    raise
  except Exception as exc:
    raise ValueError(
        f"Input file is corrupt or unreadable as Excel ({excel_path}): {exc}"
    ) from exc

  if df.empty:
    raise ValueError(
        f"Sheet '{sheet_name}' in {excel_path} contains 0 rows."
    )

  missing_cols = sorted(REQUIRED_COLUMNS - set(df.columns))
  if missing_cols:
    raise ValueError(
        f"Missing required columns in {excel_path} [{sheet_name}]:"
        f" {missing_cols}"
    )


def verify_raw_data(db_path: Path) -> None:
  """Fail fast if ingestion produced an empty raw table."""
  if not db_path.exists():
    raise RuntimeError(
        f"Expected SQLite database at {db_path}, but it does not exist."
    )

  with sqlite3.connect(db_path) as conn:
    total_rows = conn.execute(
        "SELECT COUNT(*) FROM raw_retail_transactions"
    ).fetchone()[0]
    null_customers = conn.execute(
        "SELECT COUNT(*) FROM raw_retail_transactions WHERE customer_id IS NULL"
    ).fetchone()[0]
    non_positive_qty = conn.execute(
        "SELECT COUNT(*) FROM raw_retail_transactions WHERE quantity <= 0"
    ).fetchone()[0]

  if total_rows <= 0:
    raise RuntimeError(
        "raw_retail_transactions has 0 rows; aborting downstream build."
    )

  logging.info(
      "Data check passed: total_rows=%d, null_customers=%d, non_positive_qty=%d",
      total_rows,
      null_customers,
      non_positive_qty,
  )


def main() -> int:
  configure_logging()
  started_at = datetime.now(timezone.utc).isoformat()
  excel_path = get_excel_path()
  sheet_name = get_sheet_name()
  db_path = get_db_path()

  logging.info("Starting retail pipeline run at %s", started_at)

  try:
    validate_input_file(excel_path=excel_path, sheet_name=sheet_name)
    ingest_online_retail(excel_path=excel_path, sheet_name=sheet_name)
    verify_raw_data(db_path=db_path)
    build_processed_tables()
    run_mapreduce_retail()
    logging.info("Pipeline run completed successfully.")
    return 0
  except Exception:
    logging.exception("Pipeline run failed.")
    return 1


if __name__ == "__main__":
  sys.exit(main())
