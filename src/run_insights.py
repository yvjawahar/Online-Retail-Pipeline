from contextlib import closing
import os
from pathlib import Path
import sqlite3


def get_db_path() -> Path:
  return Path(os.getenv("DB_PATH", "data/project.db"))


def split_sql_queries(sql_text: str) -> list[tuple[str, str]]:
  """Return (title, query) pairs from a .sql file with optional -- comment headers."""
  queries: list[tuple[str, str]] = []
  current_title = "Query"
  buffer: list[str] = []

  for line in sql_text.splitlines():
    stripped = line.strip()
    if stripped.startswith("--") and not buffer:
      current_title = stripped.lstrip("-").strip()
      continue
    if not stripped and not buffer:
      continue

    buffer.append(line)
    if stripped.endswith(";"):
      query = "\n".join(buffer).strip()
      if query:
        queries.append((current_title, query))
      current_title = "Query"
      buffer = []

  return queries


def print_table(headers: list[str], rows: list[tuple]) -> None:
  if not rows:
    print("(no rows returned)\n")
    return

  str_rows = [["" if val is None else str(val) for val in row] for row in rows]
  widths = [
      max(len(h), *(len(r[i]) for r in str_rows))
      for i, h in enumerate(headers)
  ]

  sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
  header_line = (
      "| "
      + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
      + " |"
  )

  print(sep)
  print(header_line)
  print(sep)
  for r in str_rows:
    print(
        "| "
        + " | ".join(r[i].ljust(widths[i]) for i in range(len(headers)))
        + " |"
    )
  print(sep)
  print()


def run_insights(sql_file: Path = Path("sql/insights.sql")) -> None:
  db_path = get_db_path()
  if not db_path.exists():
    raise FileNotFoundError(
        f"Database not found at {db_path}. Run src/load_orders.py first."
    )

  sql_text = sql_file.read_text(encoding="utf-8")
  queries = split_sql_queries(sql_text)

  with closing(sqlite3.connect(db_path)) as conn:
    cursor = conn.cursor()
    for title, query in queries:
      print(f"=== {title} ===")
      cursor.execute(query)
      headers = [col[0] for col in cursor.description]
      rows = cursor.fetchall()
      print_table(headers, rows)


if __name__ == "__main__":
  run_insights()
