from datetime import datetime
import os
from pathlib import Path
import sqlite3
import sys

from airflow.decorators import dag, task
import yaml

CONFIG_PATH = Path(
    os.getenv("RETAIL_PIPELINE_CONFIG", "/path/to/project/pipeline_config.yml")
)


def load_config() -> dict:
  with CONFIG_PATH.open("r", encoding="utf-8") as handle:
    return yaml.safe_load(handle)


def ensure_project_on_path(project_dir: str) -> None:
  if project_dir not in sys.path:
    sys.path.insert(0, project_dir)


@dag(
    dag_id="online_retail_sqlite_mapreduce",
    schedule="0 3 * * *",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    tags=["retail", "sqlite", "mapreduce"],
)
def retail_pipeline_dag():

  @task
  def ingest_excel_task() -> dict:
    cfg = load_config()
    ensure_project_on_path(cfg["pipeline"]["project_dir"])
    os.environ["DB_PATH"] = cfg["pipeline"]["db_path"]

    from src.ingest_excel import ingest_online_retail

    ingest_online_retail(
        excel_path=Path(cfg["pipeline"]["excel_path"]),
        sheet_name=cfg["pipeline"]["sheet_name"],
    )
    return {
        "db_path": cfg["pipeline"]["db_path"],
        "min_total_rows": cfg["quality_checks"]["min_total_rows"],
        "max_null_customer_ratio": cfg["quality_checks"][
            "max_null_customer_ratio"
        ],
    }

  @task
  def quality_check_task(meta: dict) -> dict:
    db_path = Path(meta["db_path"])
    if not db_path.exists():
      raise FileNotFoundError(f"Database missing at {db_path}")

    with sqlite3.connect(db_path) as conn:
      total_rows = conn.execute(
          "SELECT COUNT(*) FROM raw_retail_transactions"
      ).fetchone()[0]
      null_customers = conn.execute(
          "SELECT COUNT(*) FROM raw_retail_transactions WHERE customer_id IS NULL"
      ).fetchone()[0]

    if total_rows < meta["min_total_rows"]:
      raise ValueError(
          f"Row count {total_rows} below minimum {meta['min_total_rows']}"
      )

    null_ratio = null_customers / total_rows
    if null_ratio > meta["max_null_customer_ratio"]:
      raise ValueError(
          f"Null customer ratio {null_ratio:.2f} exceeded limit"
          f" {meta['max_null_customer_ratio']:.2f}"
      )

    return {"total_rows": total_rows, "null_ratio": round(null_ratio, 4)}

  @task
  def build_processed_task(check_result: dict) -> str:
    cfg = load_config()
    ensure_project_on_path(cfg["pipeline"]["project_dir"])
    os.environ["DB_PATH"] = cfg["pipeline"]["db_path"]

    from src.build_processed import build_processed_tables

    build_processed_tables()
    return f"Processed SQL tables built from {check_result['total_rows']} raw rows"

  @task
  def mapreduce_task(processed_status: str) -> str:
    cfg = load_config()
    ensure_project_on_path(cfg["pipeline"]["project_dir"])
    os.environ["DB_PATH"] = cfg["pipeline"]["db_path"]

    from src.mapreduce_retail import run_mapreduce_retail

    run_mapreduce_retail()
    return f"{processed_status}; MapReduce completed"

  ingested = ingest_excel_task()
  checked = quality_check_task(ingested)
  processed = build_processed_task(checked)
  mapreduce_task(processed)


dag = retail_pipeline_dag()
