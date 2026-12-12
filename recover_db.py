from contextlib import closing
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SOURCE_DB = BASE_DIR / "videos.db"
RECOVERED_DB = BASE_DIR / "videos_recovered.db"

if not SOURCE_DB.exists():
    print("ERROR: videos.db was not found.")
    raise SystemExit(1)

if RECOVERED_DB.exists():
    print("ERROR: videos_recovered.db already exists.")
    print("Keep it safe; rename it before trying again.")
    raise SystemExit(1)

try:
    with closing(sqlite3.connect(str(SOURCE_DB))) as source:
        integrity = source.execute("PRAGMA integrity_check").fetchone()

        if integrity is None or integrity[0] != "ok":
            print("Database is corrupted or unreadable.")
            print(f"Integrity check result: {integrity}")
            raise SystemExit(1)

        with closing(sqlite3.connect(str(RECOVERED_DB))) as destination:
            source.backup(destination)
            destination.commit()

    print("Database was backed up successfully to:", RECOVERED_DB)
    print("The recovered copy was created without changing the original file.")

except sqlite3.DatabaseError as error:
    print("Database error:", error)
    print("This file is likely corrupted or incompatible with SQLite.")
    print("Use a valid backup or recover with sqlite3 recovery tools.")
    raise SystemExit(1)
except Exception as error:
    print("Unexpected error:", error)
    raise SystemExit(1)