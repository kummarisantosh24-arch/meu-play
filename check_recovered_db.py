from contextlib import closing
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "videos_recovered.db"

if not DB_PATH.exists():
    print("Recovered database not found.")
else:
    try:
        with closing(sqlite3.connect(
            DB_PATH.as_uri() + "?mode=ro",
            uri=True
        )) as conn:
            print(
                "Integrity:",
                conn.execute("PRAGMA integrity_check").fetchall()
            )
            print(
                "Tables:",
                conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table'"
                ).fetchall()
            )
    except sqlite3.Error as error:
        print("Recovery check error:", error)