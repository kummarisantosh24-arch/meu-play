from contextlib import closing
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "videos_backup.db"

if not DB_PATH.exists():
    print("Error: Database backup file not found.")
else:
    try:
        with closing(sqlite3.connect(DB_PATH)) as connection:
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()

            result = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()

            print("Database:", DB_PATH)
            print("Tables:", tables)
            print("Database check:", result[0])

    except sqlite3.Error as error:
        print("Database error:", error)