from contextlib import closing
import os
from pathlib import Path
import sqlite3


def get_db_path() -> Path:
  raw_path = os.getenv("DB_PATH", "data/project.db")
  db_path = Path(raw_path)
  db_path.parent.mkdir(parents=True, exist_ok=True)
  return db_path


def run_demo() -> None:
  db_path = get_db_path()

  with closing(sqlite3.connect(db_path)) as conn:
    conn.execute("PRAGMA foreign_keys = ON;")

    with conn:
      cursor = conn.cursor()
      cursor.execute("""
                CREATE TABLE IF NOT EXISTS raw_users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE
                )
                """)
      cursor.execute("""
                CREATE TABLE IF NOT EXISTS raw_events (
                    event_id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    event_name TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES raw_users (user_id)
                )
                """)

      cursor.executemany(
          "INSERT OR IGNORE INTO raw_users (user_id, username) VALUES (?, ?)",
          [(1, "alice"), (2, "bob")],
      )
      cursor.executemany(
          """
                INSERT OR IGNORE INTO raw_events (event_id, user_id, event_name)
                VALUES (?, ?, ?)
                """,
          [(101, 1, "login"), (102, 1, "export"), (103, 2, "login")],
      )

      cursor.execute("""
                CREATE TABLE IF NOT EXISTS processed_user_events AS
                SELECT
                    u.user_id,
                    u.username,
                    COUNT(e.event_id) AS event_count
                FROM raw_users AS u
                LEFT JOIN raw_events AS e ON e.user_id = u.user_id
                GROUP BY u.user_id, u.username
                """)

    cursor = conn.cursor()
    rows = cursor.execute("""
            SELECT user_id, username, event_count
            FROM processed_user_events
            ORDER BY user_id
            """).fetchall()

    for row in rows:
      print(row)


if __name__ == "__main__":
  run_demo()
